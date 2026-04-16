package domain

import (
	"time"
)

// ─── Constants ──────────────────────────────────────────────────

const (
	VideoQuality360p  = "360p"
	VideoQuality720p  = "720p"
	VideoQuality1080p = "1080p"
	MP4PathTemplate   = "public/videos/transcode/%s/%s.mp4"

	StatusPending        = "PENDING"
	StatusProcessing     = "PROCESSING"
	StatusSuccess        = "SUCCESS"
	StatusFailed         = "FAILED"
	StatusCallbackFailed = "CALLBACK_FAILED"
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

// SocialAccount represents an Instagram account registered for scraping.
type SocialAccount struct {
	ID                  uint       `gorm:"primaryKey" json:"id"`
	Platform            string     `gorm:"default:'instagram'" json:"platform"`
	AccountURL          string     `json:"account_url"`
	AccountHandle       string     `json:"account_handle"`
	MaxVideos           int        `gorm:"default:10" json:"max_videos"`
	ScrapeIntervalHours int        `gorm:"default:24" json:"scrape_interval_hours"`
	LastScrapedAt       *time.Time `json:"last_scraped_at"`
	VideoOffset         int        `json:"video_offset"`
	Status              string     `gorm:"default:'active'" json:"status"`
	CreatedAt           time.Time  `json:"created_at"`
	UpdatedAt           time.Time  `json:"updated_at"`
}

func (SocialAccount) TableName() string { return "video_social_accounts" }

// ScrapingRun tracks a single scraping execution for a social account.
type ScrapingRun struct {
	ID              uint      `gorm:"primaryKey" json:"id"`
	SocialAccountID int       `json:"social_account_id"`
	Platform        string    `gorm:"default:'instagram'" json:"platform"`
	Status          string    `gorm:"default:'running'" json:"status"`
	VideosFound     int       `gorm:"default:0" json:"videos_found"`
	VideosNew       int       `gorm:"default:0" json:"videos_new"`
	VideosSkipped   int       `gorm:"default:0" json:"videos_skipped"`
	VideosFailed    int       `gorm:"default:0" json:"videos_failed"`
	ErrorLog        *string   `json:"error_log"`
	ExecutionURL    *string   `json:"execution_url"`
	AccountName     string    `json:"account_name" gorm:"->;-:migration"`
	CreatedAt       time.Time `json:"created_at"`
	UpdatedAt       time.Time `json:"updated_at"`
}

func (ScrapingRun) TableName() string { return "video_scraping_runs" }

type VideoQualityConfig struct {
	Width, Height int
	VideoBitrate  string
	CRF           string // if non-empty, use quality-based encoding instead of fixed bitrate
	MaxRate       string
	BufSize       string
	AudioBitrate  string
}

// ─── Global Configs ──────────────────────────────────────────────

var DefaultVideoQualities = map[string]VideoQualityConfig{
	VideoQuality360p: {
		Width: 640, Height: 360,
		CRF: "28", MaxRate: "500k", BufSize: "1000k",
		AudioBitrate: "64k",
	},
	VideoQuality720p: {
		Width: 1280, Height: 720,
		CRF: "24", MaxRate: "2750k", BufSize: "5000k",
		AudioBitrate: "128k",
	},
	// VideoQuality1080p: {
	// 	Width: 1920, Height: 1080,
	// 	VideoBitrate: "5000k", MaxRate: "5500k", BufSize: "10000k",
	// 	AudioBitrate: "192k",
	// },
}

// var VideoQualityOrder = []string{VideoQuality360p, VideoQuality720p, VideoQuality1080p}
var VideoQualityOrder = []string{VideoQuality360p, VideoQuality720p}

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
