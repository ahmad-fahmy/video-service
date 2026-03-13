package usecase

import (
	"video-service/internal/config"
	"video-service/internal/domain"
)

type SummaryUsecase struct{}

func NewSummaryUsecase() *SummaryUsecase {
	return &SummaryUsecase{}
}

type ScrapingSummary struct {
	TotalRuns    int64 `json:"total_runs"`
	ContentFound int64 `json:"content_found"`
	ContentNew   int64 `json:"content_new"`
	ContentError int64 `json:"content_error"`
}

type TranscodingSummary struct {
	Total   int64 `json:"total"`
	Success int64 `json:"success"`
	Failed  int64 `json:"failed"`
	InQueue int64 `json:"in_queue"`
}

type GlobalSummary struct {
	Scraping    ScrapingSummary    `json:"scraping"`
	Transcoding TranscodingSummary `json:"transcoding"`
}

func (u *SummaryUsecase) GetSummary() (GlobalSummary, error) {
	var summary GlobalSummary

	// Scraping Summary
	config.DB.Model(&domain.ScrapingRun{}).Count(&summary.Scraping.TotalRuns)

	var scrapingStats struct {
		Found  int64
		New    int64
		Failed int64
	}
	config.DB.Model(&domain.ScrapingRun{}).Select("SUM(videos_found) as found, SUM(videos_new) as new, SUM(videos_failed) as failed").Scan(&scrapingStats)

	summary.Scraping.ContentFound = scrapingStats.Found
	summary.Scraping.ContentNew = scrapingStats.New
	summary.Scraping.ContentError = scrapingStats.Failed

	// Transcoding Summary
	config.DB.Model(&domain.TranscodingJob{}).Count(&summary.Transcoding.Total)
	config.DB.Model(&domain.TranscodingJob{}).Where("status = ?", domain.StatusSuccess).Count(&summary.Transcoding.Success)
	config.DB.Model(&domain.TranscodingJob{}).Where("status = ?", domain.StatusFailed).Count(&summary.Transcoding.Failed)
	config.DB.Model(&domain.TranscodingJob{}).Where("status IN ?", []string{domain.StatusPending, domain.StatusProcessing}).Count(&summary.Transcoding.InQueue)

	return summary, nil
}
