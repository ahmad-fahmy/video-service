package helper

import (
	"github.com/labstack/echo/v4"
)

type PaginationMeta struct {
	Page    int   `json:"page"`
	PerPage int   `json:"perPage"`
	MaxPage int   `json:"maxPage"`
	Total   int64 `json:"total"`
}

type Meta struct {
	Pagination *PaginationMeta `json:"pagination,omitempty"`
	Message    string          `json:"message"`
}

type StandardResponse struct {
	Code int         `json:"code"`
	Meta Meta        `json:"meta"`
	Data interface{} `json:"data"`
}

func JSONResponse(c echo.Context, code int, message string, data interface{}) error {
	return c.JSON(code, StandardResponse{
		Code: code,
		Meta: Meta{
			Message: message,
		},
		Data: data,
	})
}

func JSONPaginationResponse(c echo.Context, code int, message string, data interface{}, page, perPage, maxPage int, total int64) error {
	return c.JSON(code, StandardResponse{
		Code: code,
		Meta: Meta{
			Message: message,
			Pagination: &PaginationMeta{
				Page:    page,
				PerPage: perPage,
				MaxPage: maxPage,
				Total:   total,
			},
		},
		Data: data,
	})
}
