package config

import (
	"context"
	"fmt"
	"os"

	"video-service/internal/domain"

	"github.com/aws/aws-sdk-go-v2/aws"
	"github.com/aws/aws-sdk-go-v2/config"
	"github.com/aws/aws-sdk-go-v2/credentials"
	"github.com/aws/aws-sdk-go-v2/service/s3"
	"gorm.io/driver/postgres"
	"gorm.io/gorm"
	"gorm.io/gorm/logger"
)

var (
	DB       *gorm.DB
	S3Client *s3.Client
)

func SetupDB() {
	dsn := os.Getenv("SQL_DB_WRITE_DSN")
	if dsn == "" {
		panic("SQL_DB_WRITE_DSN is required")
	}
	var err error
	DB, err = gorm.Open(postgres.Open(dsn), &gorm.Config{
		Logger: logger.Default.LogMode(logger.Info),
	})
	if err != nil {
		panic(fmt.Sprintf("failed to connect database: %v", err))
	}

	// Auto Migration
	DB.AutoMigrate(
		&domain.TranscodingJob{},
		&domain.SocialAccount{},
		&domain.ScrapingRun{},
	)
}

func SetupS3() {
	s3AccessKey := os.Getenv("S3_ACCESS_KEY_PORTAL")
	s3SecretKey := os.Getenv("S3_SECRET_KEY_PORTAL")
	s3Region := os.Getenv("S3_REGION_PORTAL")
	s3Endpoint := os.Getenv("S3_ENDPOINT_PORTAL")

	cfg, err := config.LoadDefaultConfig(context.TODO(),
		config.WithRegion(s3Region),
		config.WithCredentialsProvider(credentials.NewStaticCredentialsProvider(s3AccessKey, s3SecretKey, "")),
	)
	if err != nil {
		panic(fmt.Sprintf("unable to load S3 SDK config: %v", err))
	}
	S3Client = s3.NewFromConfig(cfg, func(o *s3.Options) {
		if s3Endpoint != "" {
			o.BaseEndpoint = aws.String(s3Endpoint)
		}
	})
}
