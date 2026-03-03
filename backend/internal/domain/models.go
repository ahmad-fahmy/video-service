package domain

import (
	"time"
)

// ─── Constants ──────────────────────────────────────────────────

const (
	VideoQuality360p  = "360p"
	VideoQuality720p  = "720p"
	VideoQuality1080p = "1080p"
	MP4PathTemplate   = "public/campaign/%s/%s.mp4"

	StatusPending    = "PENDING"
	StatusProcessing = "PROCESSING"
	StatusSuccess    = "SUCCESS"
	StatusFailed     = "FAILED"
)

// ─── Models ─────────────────────────────────────────────────────

type TranscodingJob struct {
	ID         uint      `gorm:"primaryKey" json:"id"`
	VideoID    int       `json:"videoId"`
	VideoCode  string    `gorm:"index" json:"videoCode"`
	VideoURL   string    `json:"videoUrl"`
	Status     string    `gorm:"default:PENDING" json:"status"`
	Duration   int       `json:"duration"`
	RenderInfo string    `gorm:"type:jsonb" json:"renderInfo"` // Stores VideoVersion JSON
	ErrorMsg   string    `json:"errorMsg"`
	RetryCount int       `gorm:"default:0" json:"retryCount"`
	CreatedAt  time.Time `json:"createdAt"`
	UpdatedAt  time.Time `json:"updatedAt"`
}

func (TranscodingJob) TableName() string {
	return "video_transcoding_jobs"
}

type VideoQualityConfig struct {
	Width, Height int
	VideoBitrate  string
	MaxRate       string
	BufSize       string
	AudioBitrate  string
}

// ─── Global Configs ──────────────────────────────────────────────

var DefaultVideoQualities = map[string]VideoQualityConfig{
	VideoQuality360p: {
		Width: 640, Height: 360,
		VideoBitrate: "500k", MaxRate: "550k", BufSize: "1000k",
		AudioBitrate: "64k",
	},
	// VideoQuality720p: {
	// 	Width: 1280, Height: 720,
	// 	VideoBitrate: "2500k", MaxRate: "2750k", BufSize: "5000k",
	// 	AudioBitrate: "128k",
	// },
	// VideoQuality1080p: {
	// 	Width: 1920, Height: 1080,
	// 	VideoBitrate: "5000k", MaxRate: "5500k", BufSize: "10000k",
	// 	AudioBitrate: "192k",
	// },
}

// var VideoQualityOrder = []string{VideoQuality360p, VideoQuality720p, VideoQuality1080p}
var VideoQualityOrder = []string{VideoQuality360p}

// ─── Payloads ───────────────────────────────────────────────────

type TranscodeVideoPayload struct {
	VideoID   int    `json:"videoId"`
	VideoCode string `json:"videoCode"`
	VideoURL  string `json:"videoUrl"`
}

type VideoVersion struct {
	Video360pUrl string `json:"video360pUrl"`
	Video720pUrl string `json:"video720pUrl"`
	// Video1080pUrl string `json:"video1080pUrl"`
}

type TranscodingCallbackPayload struct {
	VideoCode     string       `json:"videoCode"`
	VideoVersion  VideoVersion `json:"videoVersion"`
	VideoDuration int          `json:"videoDuration"`
}
