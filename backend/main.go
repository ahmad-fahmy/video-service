package main

import (
	"fmt"

	"video-service/internal/api"
	"video-service/internal/config"
	"video-service/internal/worker"

	"github.com/joho/godotenv"
)

func main() {
	godotenv.Load()
	fmt.Println("Starting Video Transcoding Service...")

	// 1. Initial Setup
	config.SetupDB()
	config.SetupS3()

	// 2. Start API Server (Parallel)
	go api.StartHTTPServer()

	// 3. Kafka Worker
	worker.StartKafkaWorker()
}
