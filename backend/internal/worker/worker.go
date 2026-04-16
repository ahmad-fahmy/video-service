package worker

import (
	"context"
	"encoding/json"
	"fmt"
	"net"
	"os"
	"os/signal"
	"path/filepath"
	"strings"
	"syscall"
	"time"

	"video-service/internal/config"
	"video-service/internal/domain"
	"video-service/pkg/helper"

	"github.com/segmentio/kafka-go"
)

type kafkaResolver struct{}

func (r *kafkaResolver) LookupHost(ctx context.Context, host string) ([]string, error) {
	if host == "localhost" || host == "127.0.0.1" || host == "::1" {
		return []string{"host.docker.internal"}, nil
	}
	return net.DefaultResolver.LookupHost(ctx, host)
}

func StartKafkaWorker() {
	kafkaBrokers := strings.Split(os.Getenv("KAFKA_BROKERS"), ",")
	transcodingTopic := os.Getenv("KAFKA_TOPIC_VIDEO_TRANSCODING")

	// Custom Dialer to handle the "localhost" advertised listener issue when running in Docker.
	// This remaps any connection attempts to host-local addresses to "host.docker.internal".
	dialer := &kafka.Dialer{
		Timeout:   10 * time.Second,
		DualStack: true,
		Resolver:  &kafkaResolver{},
	}

	reader := kafka.NewReader(kafka.ReaderConfig{
		Brokers: kafkaBrokers,
		Topic:   transcodingTopic,
		GroupID: "video-transcoder-group",
		Dialer:  dialer,
	})
	defer reader.Close()

	sigChan := make(chan os.Signal, 1)
	signal.Notify(sigChan, syscall.SIGINT, syscall.SIGTERM)

	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()

	go func() {
		<-sigChan
		fmt.Println("Shutting down worker...")
		cancel()
	}()

	var transcodeSemaphore = make(chan struct{}, 2)
	fmt.Printf("Worker Listening on topic: %s\n", transcodingTopic)
	for {
		m, err := reader.ReadMessage(ctx)
		if err != nil {
			if ctx.Err() != nil {
				return
			}
			fmt.Printf("error reading message: %v\n", err)
			continue
		}

		var payload domain.TranscodeVideoPayload
		if err := json.Unmarshal(m.Value, &payload); err != nil {
			fmt.Printf("error unmarshaling payload: %v\n", err)
			continue
		}

		// Create/Update Job Entry
		var job domain.TranscodingJob
		if err := config.DB.Where("video_code = ?", payload.VideoCode).First(&job).Error; err != nil {
			job = domain.TranscodingJob{
				VideoID:    payload.VideoID,
				VideoCode:  payload.VideoCode,
				VideoURL:   payload.VideoURL,
				Status:     domain.StatusPending,
				RenderInfo: "{}",
			}
			if err := config.DB.Create(&job).Error; err != nil {
				fmt.Printf("error creating job in db: %v\n", err)
				continue
			}
			fmt.Printf("[%s] Job created in DB with ID: %d\n", job.VideoCode, job.ID)
		} else {
			if err := config.DB.Model(&job).Updates(map[string]interface{}{"status": domain.StatusPending, "error_msg": ""}).Error; err != nil {
				fmt.Printf("error updating job in db: %v\n", err)
				continue
			}
			fmt.Printf("[%s] Job reset to PENDING in DB\n", job.VideoCode)
		}

		// Process with concurrency limit of 1
		go func(j domain.TranscodingJob) {
			fmt.Printf("[%s] Job queued. Waiting for available slot...\n", j.VideoCode)
			transcodeSemaphore <- struct{}{}
			defer func() { <-transcodeSemaphore }()
			ProcessTranscoding(&j)
		}(job)
	}
}

func ProcessTranscoding(job *domain.TranscodingJob) {
	fmt.Printf("[%s] Starting process...\n", job.VideoCode)
	if err := config.DB.Model(job).Update("status", domain.StatusProcessing).Error; err != nil {
		fmt.Printf("[%s] error updating status to PROCESSING: %v\n", job.VideoCode, err)
	}

	workDir := fmt.Sprintf("/tmp/transcode/%s", job.VideoCode)
	os.MkdirAll(workDir, 0755)
	defer os.RemoveAll(workDir)

	inputPath := filepath.Join(workDir, "input.mp4")
	if err := helper.DownloadFile(job.VideoURL, inputPath); err != nil {
		MarkFailed(job, fmt.Sprintf("download failed: %v", err))
		return
	}

	duration, err := helper.GetVideoDuration(inputPath)
	if err != nil {
		fmt.Printf("[%s] ffprobe failed: %v\n", job.VideoCode, err)
	}
	config.DB.Model(job).Update("duration", duration)

	s3Bucket := os.Getenv("S3_BUCKET_PORTAL")
	mp4URLs := make(map[string]string)
	for _, quality := range domain.VideoQualityOrder {
		cfg := domain.DefaultVideoQualities[quality]
		outputPath := filepath.Join(workDir, quality+".mp4")

		if err := helper.TranscodeMp4(inputPath, outputPath, cfg); err != nil {
			MarkFailed(job, fmt.Sprintf("ffmpeg %s failed: %v", quality, err))
			return
		}

		s3Key := fmt.Sprintf(domain.MP4PathTemplate, job.VideoCode, quality)
		s3URL, err := helper.UploadToS3(config.S3Client, s3Bucket, outputPath, s3Key)
		if err != nil {
			MarkFailed(job, fmt.Sprintf("upload %s failed: %v", quality, err))
			return
		}
		mp4URLs[quality] = s3URL
		fmt.Printf("[%s] %s uploaded: %s\n", job.VideoCode, quality, s3URL)
	}

	// Success!
	version := domain.VideoVersion{
		Video360pUrl: mp4URLs[domain.VideoQuality360p],
		Video720pUrl: mp4URLs[domain.VideoQuality720p],
		// Video1080pUrl: mp4URLs[domain.VideoQuality1080p],
	}
	versionJSON, _ := json.Marshal(version)

	config.DB.Model(job).Updates(map[string]interface{}{
		"status":      domain.StatusSuccess,
		"render_info": string(versionJSON),
	})

	// Notify Portal
	callbackURLTemplate := os.Getenv("PORTAL_CALLBACK_URL")
	callbackURL := fmt.Sprintf(callbackURLTemplate, job.VideoCode)
	if err := helper.HitCallback(callbackURL, domain.TranscodingCallbackPayload{
		VideoCode:     job.VideoCode,
		VideoVersion:  version,
		VideoDuration: duration,
	}); err != nil {
		fmt.Printf("Callback URL: %s\n", callbackURL)
		fmt.Printf("[%s] callback failed: %v\n", job.VideoCode, err)
		MarkCallbackFailed(job, fmt.Sprintf("callback failed: %v", err))
	}
}

func MarkCallbackFailed(job *domain.TranscodingJob, errMsg string) {
	fmt.Printf("[%s] CALLBACK FAILED: %s\n", job.VideoCode, errMsg)
	config.DB.Model(job).Updates(map[string]interface{}{
		"status":    domain.StatusCallbackFailed,
		"error_msg": errMsg,
	})
}

func MarkFailed(job *domain.TranscodingJob, errMsg string) {
	fmt.Printf("[%s] FAILED: %s\n", job.VideoCode, errMsg)
	config.DB.Model(job).Updates(map[string]interface{}{
		"status":    domain.StatusFailed,
		"error_msg": errMsg,
	})
}
