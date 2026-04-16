package api

import (
	"fmt"
	"math"
	"net/http"
	"os"
	"strconv"
	"strings"

	"video-service/internal/config"
	"video-service/internal/domain"
	"video-service/internal/usecase"
	"video-service/internal/worker"
	"video-service/pkg/helper"

	"github.com/labstack/echo/v4"
	"github.com/labstack/echo/v4/middleware"
)

func StartHTTPServer() {
	e := echo.New()
	e.Use(middleware.Logger())
	e.Use(middleware.Recover())
	e.Use(middleware.CORS())

	// ── Transcoding Jobs ──────────────────────────────────────────
	e.GET("/api/jobs", handleListJobs)
	e.POST("/api/jobs/:id/retry", handleRetryJob)

	// ── Social Accounts ───────────────────────────────────────────
	socialAccountHandler := NewSocialAccountHandler(usecase.NewSocialAccountUsecase())
	e.GET("/api/social-accounts", socialAccountHandler.GetAll)
	e.GET("/api/social-accounts/pending", socialAccountHandler.GetPending)
	e.POST("/api/social-accounts", socialAccountHandler.Create)
	e.PUT("/api/social-accounts/:id", socialAccountHandler.Update)
	e.DELETE("/api/social-accounts/:id", socialAccountHandler.Delete)

	// ── Scraping Runs ─────────────────────────────────────────────
	scrapingRunHandler := NewScrapingRunHandler(usecase.NewScrapingRunUsecase())
	e.GET("/api/scraping-runs", scrapingRunHandler.List)
	e.POST("/api/scraping-runs", scrapingRunHandler.Create)
	e.PATCH("/api/scraping-runs/:id", scrapingRunHandler.Update)

	// ── Summary ───────────────────────────────────────────────────
	summaryHandler := NewSummaryHandler(usecase.NewSummaryUsecase())
	e.GET("/api/summary", summaryHandler.GetSummary)

	port := os.Getenv("API_PORT")
	if port == "" {
		port = "9000"
	}
	fmt.Printf("API Server starting on port %s\n", port)
	e.Logger.Fatal(e.Start(":" + port))
}

// ── Transcoding Job Handlers ──────────────────────────────────────

func handleListJobs(c echo.Context) error {
	page, _ := strconv.Atoi(c.QueryParam("page"))
	if page <= 0 {
		page = 1
	}
	limit, _ := strconv.Atoi(c.QueryParam("limit"))
	if limit <= 0 {
		limit = 10
	}
	search := c.QueryParam("search")
	statusParam := c.QueryParam("status")
	var status []string
	if statusParam != "" {
		status = strings.Split(statusParam, ",")
	}

	var jobs []domain.TranscodingJob
	var total int64

	db := config.DB.Model(&domain.TranscodingJob{})
	if search != "" {
		db = db.Where("video_code ILIKE ?", "%"+search+"%")
	}
	if len(status) > 0 {
		db = db.Where("status IN ?", status)
	}

	db.Count(&total)

	offset := (page - 1) * limit
	db.Order("created_at desc").Offset(offset).Limit(limit).Find(&jobs)

	maxPage := int(math.Ceil(float64(total) / float64(limit)))
	return helper.JSONPaginationResponse(c, http.StatusOK, "success", jobs, page, limit, maxPage, total)
}

func handleRetryJob(c echo.Context) error {
	id := c.Param("id")
	var job domain.TranscodingJob
	if err := config.DB.First(&job, id).Error; err != nil {
		return c.String(http.StatusNotFound, "Job not found")
	}
	config.DB.Model(&job).Updates(map[string]interface{}{
		"status":      domain.StatusPending,
		"retry_count": job.RetryCount + 1,
		"error_msg":   "",
	})
	go worker.ProcessTranscoding(&job)
	return c.String(http.StatusOK, "Retry triggered")
}
