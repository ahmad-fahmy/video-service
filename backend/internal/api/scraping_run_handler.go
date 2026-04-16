package api

import (
	"math"
	"net/http"
	"strconv"
	"strings"

	"video-service/internal/usecase"
	"video-service/pkg/helper"

	"github.com/labstack/echo/v4"
)

// ScrapingRunHandler handles HTTP requests for /api/scraping-runs.
type ScrapingRunHandler struct {
	uc *usecase.ScrapingRunUsecase
}

func NewScrapingRunHandler(uc *usecase.ScrapingRunUsecase) *ScrapingRunHandler {
	return &ScrapingRunHandler{uc: uc}
}

// List godoc
// GET /api/scraping-runs
func (h *ScrapingRunHandler) List(c echo.Context) error {
	page, _ := strconv.Atoi(c.QueryParam("page"))
	if page <= 0 {
		page = 1
	}
	limit, _ := strconv.Atoi(c.QueryParam("perPage"))
	if limit <= 0 {
		limit = 10
	}

	statusParam := c.QueryParam("status")
	var status []string
	if statusParam != "" {
		status = strings.Split(statusParam, ",")
	}
	socialAccountID, _ := strconv.Atoi(c.QueryParam("socialAccountId"))
	orderParam := c.QueryParam("order")

	runs, total, err := h.uc.List(page, limit, status, socialAccountID, orderParam)
	if err != nil {
		return helper.JSONResponse(c, http.StatusInternalServerError, "query failed", nil)
	}

	maxPage := int(math.Ceil(float64(total) / float64(limit)))
	return helper.JSONPaginationResponse(c, http.StatusOK, "success", runs, page, limit, maxPage, total)
}

// Create godoc
// POST /api/scraping-runs
// Creates a new scraping run record (platform always 'instagram', status 'running').
func (h *ScrapingRunHandler) Create(c echo.Context) error {
	var req struct {
		SocialAccountID int `json:"social_account_id"`
	}
	if err := c.Bind(&req); err != nil {
		return c.JSON(http.StatusBadRequest, echo.Map{"error": err.Error()})
	}
	if req.SocialAccountID == 0 {
		return c.JSON(http.StatusBadRequest, echo.Map{"error": "social_account_id is required"})
	}

	run, err := h.uc.Create(req.SocialAccountID)
	if err != nil {
		return helper.JSONResponse(c, http.StatusInternalServerError, "create failed", nil)
	}

	return helper.JSONResponse(c, http.StatusCreated, "success", run)
}

// Update godoc
// PATCH /api/scraping-runs/:id
// Partial-updates a scraping run (status, video counters, error_log).
func (h *ScrapingRunHandler) Update(c echo.Context) error {
	id := c.Param("id")

	var req usecase.UpdateScrapingRunRequest
	if err := c.Bind(&req); err != nil {
		return c.JSON(http.StatusBadRequest, echo.Map{"error": err.Error()})
	}

	found, err := h.uc.Update(id, req)
	if err != nil {
		if usecase.IsNoFields(err) {
			return helper.JSONResponse(c, http.StatusBadRequest, "no fields to update", nil)
		}
		return helper.JSONResponse(c, http.StatusInternalServerError, "update failed", nil)
	}
	if !found {
		return helper.JSONResponse(c, http.StatusNotFound, "scraping run not found", nil)
	}
	return helper.JSONResponse(c, http.StatusOK, "updated", nil)
}
