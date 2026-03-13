package api

import (
	"math"
	"net/http"
	"strconv"

	"video-service/internal/usecase"
	"video-service/pkg/helper"

	"github.com/labstack/echo/v4"
)

// SocialAccountHandler handles HTTP requests for /api/social-accounts.
type SocialAccountHandler struct {
	uc *usecase.SocialAccountUsecase
}

func NewSocialAccountHandler(uc *usecase.SocialAccountUsecase) *SocialAccountHandler {
	return &SocialAccountHandler{uc: uc}
}

// GetAll godoc
// GET /api/social-accounts
func (h *SocialAccountHandler) GetAll(c echo.Context) error {
	page, _ := strconv.Atoi(c.QueryParam("page"))
	if page <= 0 {
		page = 1
	}
	limit, _ := strconv.Atoi(c.QueryParam("perPage"))
	if limit <= 0 {
		limit = 10
	}

	accounts, total, err := h.uc.List(page, limit)
	if err != nil {
		return helper.JSONResponse(c, http.StatusInternalServerError, "query failed", nil)
	}

	maxPage := int(math.Ceil(float64(total) / float64(limit)))
	return helper.JSONPaginationResponse(c, http.StatusOK, "success", accounts, page, limit, maxPage, total)
}

// GetPending godoc
// GET /api/social-accounts/pending
// Returns accounts that are due for a scraping run.
func (h *SocialAccountHandler) GetPending(c echo.Context) error {
	accounts, err := h.uc.GetPending()
	if err != nil {
		return helper.JSONResponse(c, http.StatusInternalServerError, "query failed", nil)
	}
	return helper.JSONResponse(c, http.StatusOK, "success", accounts)
}

// Create godoc
// POST /api/social-accounts
func (h *SocialAccountHandler) Create(c echo.Context) error {
	var req struct {
		Platform            string `json:"platform"`
		AccountURL          string `json:"account_url"`
		AccountHandle       string `json:"account_handle"`
		MaxVideos           int    `json:"max_videos"`
		ScrapeIntervalHours int    `json:"scrape_interval_hours"`
		VideoOffset         int    `json:"video_offset"`
		Status              string `json:"status"`
	}
	if err := c.Bind(&req); err != nil {
		return c.JSON(http.StatusBadRequest, echo.Map{"error": err.Error()})
	}

	account, err := h.uc.Create(req.Platform, req.AccountURL, req.AccountHandle, req.MaxVideos, req.ScrapeIntervalHours, req.VideoOffset, req.Status)
	if err != nil {
		return helper.JSONResponse(c, http.StatusInternalServerError, "create failed", nil)
	}
	return helper.JSONResponse(c, http.StatusCreated, "success", account)
}

// Update godoc
// PUT /api/social-accounts/:id
// Partial-updates a social account (e.g. last_scraped_at after a run).
func (h *SocialAccountHandler) Update(c echo.Context) error {
	id := c.Param("id")

	var req usecase.UpdateSocialAccountRequest
	if err := c.Bind(&req); err != nil {
		return helper.JSONResponse(c, http.StatusBadRequest, err.Error(), nil)
	}

	found, err := h.uc.Update(id, req)
	if err != nil {
		if err == usecase.ErrFutureTimestamp {
			return helper.JSONResponse(c, http.StatusBadRequest, err.Error(), nil)
		}
		return helper.JSONResponse(c, http.StatusInternalServerError, "update failed", nil)
	}
	if !found {
		return helper.JSONResponse(c, http.StatusNotFound, "social account not found", nil)
	}
	return helper.JSONResponse(c, http.StatusOK, "updated", nil)
}

// Delete godoc
// DELETE /api/social-accounts/:id
func (h *SocialAccountHandler) Delete(c echo.Context) error {
	id := c.Param("id")
	if err := h.uc.Delete(id); err != nil {
		return c.JSON(http.StatusInternalServerError, echo.Map{"error": "delete failed"})
	}
	return c.NoContent(http.StatusNoContent)
}
