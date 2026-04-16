package api

import (
	"net/http"
	"video-service/internal/usecase"
	"video-service/pkg/helper"

	"github.com/labstack/echo/v4"
)

type SummaryHandler struct {
	uc *usecase.SummaryUsecase
}

func NewSummaryHandler(uc *usecase.SummaryUsecase) *SummaryHandler {
	return &SummaryHandler{uc: uc}
}

func (h *SummaryHandler) GetSummary(c echo.Context) error {
	summary, err := h.uc.GetSummary()
	if err != nil {
		return helper.JSONResponse(c, http.StatusInternalServerError, "failed to get summary", nil)
	}
	return helper.JSONResponse(c, http.StatusOK, "success", summary)
}
