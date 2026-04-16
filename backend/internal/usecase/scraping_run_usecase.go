package usecase

import (
	"time"

	"video-service/internal/config"
	"video-service/internal/domain"
)

// ScrapingRunUsecase handles business logic for video_scraping_runs.
type ScrapingRunUsecase struct{}

func NewScrapingRunUsecase() *ScrapingRunUsecase {
	return &ScrapingRunUsecase{}
}

// List returns scraping runs with pagination and optional filters.
func (u *ScrapingRunUsecase) List(page, limit int, status []string, socialAccountID int, orderParam string) ([]domain.ScrapingRun, int64, error) {
	var runs []domain.ScrapingRun
	var total int64

	db := config.DB.Model(&domain.ScrapingRun{})

	if len(status) > 0 {
		db = db.Where("video_scraping_runs.status IN ?", status)
	}
	if socialAccountID > 0 {
		db = db.Where("video_scraping_runs.social_account_id = ?", socialAccountID)
	}

	db.Count(&total)

	orderClause := "video_scraping_runs.created_at desc"
	if orderParam == "id_asc" {
		orderClause = "video_scraping_runs.id asc"
	} else if orderParam == "id_desc" {
		orderClause = "video_scraping_runs.id desc"
	}

	offset := (page - 1) * limit
	err := db.Select("video_scraping_runs.*, video_social_accounts.account_handle as account_name").
		Joins("LEFT JOIN video_social_accounts ON video_social_accounts.id = video_scraping_runs.social_account_id").
		Order(orderClause).
		Offset(offset).Limit(limit).
		Scan(&runs).Error

	if err != nil {
		return nil, 0, err
	}
	if runs == nil {
		runs = []domain.ScrapingRun{}
	}
	return runs, total, nil
}

// Create inserts a new video_scraping_runs row with status 'running'.
// Platform is always 'instagram'.
func (u *ScrapingRunUsecase) Create(socialAccountID int) (domain.ScrapingRun, error) {
	run := domain.ScrapingRun{
		SocialAccountID: socialAccountID,
		Platform:        "instagram",
		Status:          "running",
	}
	err := config.DB.Create(&run).Error
	return run, err
}

// UpdateScrapingRunRequest holds the optional fields that may be updated
// on a scraping run.
type UpdateScrapingRunRequest struct {
	Status        *string `json:"status"`
	VideosFound   *int    `json:"videos_found"`
	VideosNew     *int    `json:"videos_new"`
	VideosSkipped *int    `json:"videos_skipped"`
	VideosFailed  *int    `json:"videos_failed"`
	ErrorLog      *string `json:"error_log"`
	ExecutionURL  *string `json:"execution_url"`
}

// Update applies a partial update to the video_scraping_runs row with the given id.
// Returns (false, nil) when the id was not found.
// Returns an error when the request carries no updatable fields.
func (u *ScrapingRunUsecase) Update(id string, req UpdateScrapingRunRequest) (bool, error) {
	updates := map[string]interface{}{"updated_at": time.Now()}

	if req.Status != nil {
		updates["status"] = *req.Status
	}
	if req.VideosFound != nil {
		updates["videos_found"] = *req.VideosFound
	}
	if req.VideosNew != nil {
		updates["videos_new"] = *req.VideosNew
	}
	if req.VideosSkipped != nil {
		updates["videos_skipped"] = *req.VideosSkipped
	}
	if req.VideosFailed != nil {
		updates["videos_failed"] = *req.VideosFailed
	}
	if req.ErrorLog != nil {
		updates["error_log"] = *req.ErrorLog
	}
	if req.ExecutionURL != nil {
		updates["execution_url"] = *req.ExecutionURL
	}

	// Only updated_at was set — nothing meaningful to write.
	if len(updates) == 1 {
		return false, errNoFields
	}

	result := config.DB.Model(&domain.ScrapingRun{}).Where("id = ?", id).Updates(updates)
	if result.Error != nil {
		return false, result.Error
	}
	return result.RowsAffected > 0, nil
}
