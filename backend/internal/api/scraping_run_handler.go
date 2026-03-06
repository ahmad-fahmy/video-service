package api

import (
	"net/http"

	"video-service/internal/usecase"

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
	runs, err := h.uc.List()
	if err != nil {
		return c.JSON(http.StatusInternalServerError, echo.Map{"error": "query failed"})
	}
	return c.JSON(http.StatusOK, echo.Map{"runs": runs})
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
		return c.JSON(http.StatusInternalServerError, echo.Map{"error": "create failed"})
	}
	return c.JSON(http.StatusCreated, echo.Map{"id": run.ID})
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
			return c.JSON(http.StatusBadRequest, echo.Map{"error": "no fields to update"})
		}
		return c.JSON(http.StatusInternalServerError, echo.Map{"error": "update failed"})
	}
	if !found {
		return c.JSON(http.StatusNotFound, echo.Map{"error": "scraping run not found"})
	}
	return c.JSON(http.StatusOK, echo.Map{"message": "updated"})
}
