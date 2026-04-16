package usecase

import "errors"

// errNoFields is returned when an update request contains no updatable fields.
var errNoFields = errors.New("no fields to update")

// ErrFutureTimestamp is returned when a timestamp is in the future.
var ErrFutureTimestamp = errors.New("last scraped at cannot be in the future")

// IsNoFields reports whether err is an errNoFields error.
func IsNoFields(err error) bool {
	return errors.Is(err, errNoFields)
}
