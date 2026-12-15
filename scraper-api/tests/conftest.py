import os

# Keep the developer's local .env out of tests (Settings reads ".env" relative to cwd)
os.chdir(os.path.dirname(os.path.abspath(__file__)))
