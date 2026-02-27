package api

import (
	"fmt"
	"math"
	"net/http"
	"os"
	"strconv"

	"video-service/internal/config"
	"video-service/internal/domain"
	"video-service/internal/worker"

	"github.com/labstack/echo/v4"
	"github.com/labstack/echo/v4/middleware"
)

func StartHTTPServer() {
	e := echo.New()
	e.Use(middleware.Logger())
	e.Use(middleware.Recover())
	e.Use(middleware.CORS())

	e.GET("/jobs", func(c echo.Context) error {
		page, _ := strconv.Atoi(c.QueryParam("page"))
		if page <= 0 {
			page = 1
		}
		limit, _ := strconv.Atoi(c.QueryParam("limit"))
		if limit <= 0 {
			limit = 10
		}
		search := c.QueryParam("search")

		var jobs []domain.TranscodingJob
		var total int64

		db := config.DB.Model(&domain.TranscodingJob{})
		if search != "" {
			db = db.Where("video_code ILIKE ?", "%"+search+"%")
		}

		db.Count(&total)

		offset := (page - 1) * limit
		db.Order("created_at desc").Offset(offset).Limit(limit).Find(&jobs)

		return c.JSON(http.StatusOK, echo.Map{
			"data": jobs,
			"meta": echo.Map{
				"total":     total,
				"page":      page,
				"limit":     limit,
				"last_page": int(math.Ceil(float64(total) / float64(limit))),
			},
		})
	})

	e.POST("/jobs/:id/retry", func(c echo.Context) error {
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
	})

	port := os.Getenv("API_PORT")
	if port == "" {
		port = "9000"
	}
	fmt.Printf("API Server starting on port %s\n", port)
	e.Logger.Fatal(e.Start(":" + port))
}
