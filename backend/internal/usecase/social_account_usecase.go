package usecase

import (
	"encoding/json"
	"os"
	"strconv"
	"time"

	"video-service/internal/config"
	"video-service/internal/domain"
)

// NullableTime is a helper type to distinguish between missing field,
// null value, and empty string in JSON, specifically for time.Time.
type NullableTime struct {
	Time  time.Time
	Valid bool
	Set   bool
}

func (nt *NullableTime) UnmarshalJSON(data []byte) error {
	nt.Set = true
	if string(data) == "null" || string(data) == `""` {
		nt.Valid = false
		return nil
	}
	var t time.Time
	if err := json.Unmarshal(data, &t); err != nil {
		return err
	}
	nt.Time = t
	nt.Valid = true
	return nil
}

// SocialAccountUsecase handles business logic for video_social_accounts.
type SocialAccountUsecase struct{}

func NewSocialAccountUsecase() *SocialAccountUsecase {
	return &SocialAccountUsecase{}
}

// GetPending returns accounts that have never been scraped or whose scrape
// interval has elapsed (platform fixed to instagram).
func (u *SocialAccountUsecase) GetPending() ([]domain.SocialAccount, error) {
	// 1. Auto-cleanup stuck runs (> 1 hour)
	timeoutHours := 1
	if h := os.Getenv("SCRAPING_RUN_TIMEOUT_HOURS"); h != "" {
		if val, err := strconv.Atoi(h); err == nil {
			timeoutHours = val
		}
	}

	config.DB.Exec(
		`UPDATE video_scraping_runs 
		    SET status = 'failed', 
		        error_log = 'Run timed out (stuck)', 
		        updated_at = NOW()
		  WHERE status = 'running' 
		    AND created_at < NOW() - (? * INTERVAL '1 hour')`,
		timeoutHours,
	)

	// 2. Fetch pending accounts
	var accounts []domain.SocialAccount
	err := config.DB.Raw(
		`SELECT a.*
		   FROM video_social_accounts a
		   LEFT JOIN video_scraping_runs r ON a.id = r.social_account_id AND r.status = 'running'
		  WHERE a.status = 'active'
		    AND r.id IS NULL
		    AND (a.last_scraped_at IS NULL
		     OR a.last_scraped_at + (a.scrape_interval_hours * INTERVAL '1 hour') <= NOW())`,
	).Scan(&accounts).Error
	if err != nil {
		return nil, err
	}
	if accounts == nil {
		accounts = []domain.SocialAccount{}
	}
	return accounts, nil
}

// List returns social accounts with pagination.
func (u *SocialAccountUsecase) List(page, limit int) ([]domain.SocialAccount, int64, error) {
	var accounts []domain.SocialAccount
	var total int64

	db := config.DB.Model(&domain.SocialAccount{})
	db.Count(&total)

	offset := (page - 1) * limit
	err := db.Order("created_at desc").Offset(offset).Limit(limit).Find(&accounts).Error
	if err != nil {
		return nil, 0, err
	}
	if accounts == nil {
		accounts = []domain.SocialAccount{}
	}
	return accounts, total, nil
}

// Create inserts a new social account.
func (u *SocialAccountUsecase) Create(platform, accountURL, accountHandle string, maxVideos, interval, offset int, status string) (domain.SocialAccount, error) {
	if status == "" {
		status = "active" // fallback default
	}
	account := domain.SocialAccount{
		Platform:            platform,
		AccountURL:          accountURL,
		AccountHandle:       accountHandle,
		MaxVideos:           maxVideos,
		ScrapeIntervalHours: interval,
		VideoOffset:         offset,
		Status:              status,
	}
	err := config.DB.Create(&account).Error
	return account, err
}

// Delete removes a social account by ID.
func (u *SocialAccountUsecase) Delete(id string) error {
	return config.DB.Delete(&domain.SocialAccount{}, id).Error
}

// UpdateSocialAccountRequest holds the optional fields that may be updated on a social account.
type UpdateSocialAccountRequest struct {
	AccountURL          *string      `json:"account_url"`
	AccountHandle       *string      `json:"account_handle"`
	MaxVideos           *int         `json:"max_videos"`
	ScrapeIntervalHours *int         `json:"scrape_interval_hours"`
	LastScrapedAt       NullableTime `json:"last_scraped_at"`
	VideoOffset         *int         `json:"video_offset"`
	Status              *string      `json:"status"`
}

// Update applies a partial update to the video_social_accounts row with the given id.
// Returns (false, nil) when the id was not found.
func (u *SocialAccountUsecase) Update(id string, req UpdateSocialAccountRequest) (bool, error) {
	if req.LastScrapedAt.Set && req.LastScrapedAt.Valid && req.LastScrapedAt.Time.After(time.Now().Add(10*time.Second)) {
		return false, ErrFutureTimestamp
	}

	updates := map[string]interface{}{"updated_at": time.Now()}

	if req.AccountURL != nil {
		updates["account_url"] = *req.AccountURL
	}
	if req.AccountHandle != nil {
		updates["account_handle"] = *req.AccountHandle
	}
	if req.MaxVideos != nil {
		updates["max_videos"] = *req.MaxVideos
	}
	if req.ScrapeIntervalHours != nil {
		updates["scrape_interval_hours"] = *req.ScrapeIntervalHours
	}
	if req.LastScrapedAt.Set {
		if req.LastScrapedAt.Valid {
			updates["last_scraped_at"] = req.LastScrapedAt.Time
		} else {
			updates["last_scraped_at"] = nil
		}
	}
	if req.VideoOffset != nil {
		updates["video_offset"] = *req.VideoOffset
	}
	if req.Status != nil {
		updates["status"] = *req.Status
	}

	result := config.DB.Model(&domain.SocialAccount{}).Where("id = ?", id).Updates(updates)
	if result.Error != nil {
		return false, result.Error
	}
	return result.RowsAffected > 0, nil
}
