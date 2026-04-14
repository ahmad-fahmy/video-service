package helper

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"os"
	"os/exec"
	"strconv"
	"strings"

	"video-service/internal/domain"

	"github.com/aws/aws-sdk-go-v2/aws"
	"github.com/aws/aws-sdk-go-v2/service/s3"
)

func DownloadFile(url, destPath string) error {
	resp, err := http.Get(url)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	out, err := os.Create(destPath)
	if err != nil {
		return err
	}
	defer out.Close()
	_, err = io.Copy(out, resp.Body)
	return err
}

func TranscodeMp4(inputPath, outputPath string, cfg domain.VideoQualityConfig) error {
	vf := fmt.Sprintf("scale=%d:%d:force_original_aspect_ratio=decrease,pad=%d:%d:(ow-iw)/2:(oh-ih)/2", cfg.Width, cfg.Height, cfg.Width, cfg.Height)
	args := []string{
		"-i", inputPath, "-vf", vf, "-c:v", "libx264",
	}
	if cfg.CRF != "" {
		args = append(args, "-crf", cfg.CRF, "-maxrate", cfg.MaxRate, "-bufsize", cfg.BufSize)
	} else {
		args = append(args, "-b:v", cfg.VideoBitrate, "-maxrate", cfg.MaxRate, "-bufsize", cfg.BufSize)
	}
	args = append(args,
		"-c:a", "aac", "-b:a", cfg.AudioBitrate,
		"-preset", "medium", "-profile:v", "high", "-pix_fmt", "yuv420p",
		"-movflags", "+faststart", "-y", outputPath,
	)
	cmd := exec.Command("ffmpeg", args...)
	return cmd.Run()
}

func GetVideoDuration(inputPath string) (int, error) {
	args := []string{"-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", inputPath}
	out, err := exec.Command("ffprobe", args...).Output()
	if err != nil {
		return 0, err
	}
	f, err := strconv.ParseFloat(strings.TrimSpace(string(out)), 64)
	return int(f), err
}

func UploadToS3(s3Client *s3.Client, bucket, filePath, key string) (string, error) {
	file, err := os.Open(filePath)
	if err != nil {
		return "", err
	}
	defer file.Close()

	_, err = s3Client.PutObject(context.TODO(), &s3.PutObjectInput{
		Bucket:      aws.String(bucket),
		Key:         aws.String(key),
		Body:        file,
		ContentType: aws.String("video/mp4"),
	})
	if err != nil {
		return "", err
	}

	return fmt.Sprintf("https://%s.s3.ap-southeast-3.amazonaws.com/%s", bucket, key), nil
}

func HitCallback(url string, payload interface{}) error {
	data, _ := json.Marshal(payload)
	req, _ := http.NewRequest(http.MethodPut, url, bytes.NewBuffer(data))
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("Authorization", "Basic "+os.Getenv("PORTAL_API_KEY"))

	fmt.Println("[Callback] curl", "curl -X PUT "+url+" -H 'Content-Type: application/json' -H 'Authorization: Basic "+os.Getenv("PORTAL_API_KEY")+"' -d '"+string(data)+"'")

	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode >= 400 {
		fmt.Println("[Callback] curl", "curl -X PUT "+url+" -H 'Content-Type: application/json' -H 'Authorization: Basic "+os.Getenv("PORTAL_API_KEY")+"' -d '"+string(data)+"'")
		return fmt.Errorf("bad status: %s", resp.Status)
	}
	return nil
}
