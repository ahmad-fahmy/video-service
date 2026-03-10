module.exports = {
  apps: [
    {
      name: "video-service-scraper-api",

      script: "uv",
      args: "run uvicorn main:app --host 0.0.0.0 --port 7080",
      cwd: "/home/webadmin/video-service/scraper-api",
      interpreter: "none",
      watch: false,
      autorestart: true,
      restart_delay: 3000,

      env: {
        PYTHONUNBUFFERED: "1"
      }
    }
  ]
};