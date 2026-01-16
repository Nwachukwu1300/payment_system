#!/bin/bash
# Quick start script for Payment Authorization Simulator

set -e

echo "=========================================="
echo "Payment Authorization Simulator"
echo "Stage 0: Foundation Setup"
echo "=========================================="
echo ""

# Check if Docker is installed
if ! command -v docker &> /dev/null; then
    echo "❌ Docker is not installed. Please install Docker Desktop first."
    echo "   Visit: https://www.docker.com/products/docker-desktop"
    exit 1
fi

# Check if Docker is running
if ! docker info &> /dev/null; then
    echo "❌ Docker is not running. Please start Docker Desktop."
    exit 1
fi

echo "✅ Docker is installed and running"
echo ""

# Create .env file if it doesn't exist
if [ ! -f .env ]; then
    echo "📝 Creating .env file from template..."
    cp config/.env.example .env
    echo "✅ .env file created"
else
    echo "✅ .env file already exists"
fi
echo ""

# Build and start containers
echo "🏗️  Building and starting containers..."
echo "   This may take a few minutes on first run..."
echo ""
docker compose up --build -d

# Wait for services to be ready
echo ""
echo "⏳ Waiting for services to start..."
sleep 5

# Check if services are running
if docker compose ps | grep -q "Up"; then
    echo "✅ Containers are running"
else
    echo "❌ Failed to start containers"
    echo "   View logs with: docker compose logs"
    exit 1
fi

# Wait a bit more for app to be ready
echo "⏳ Waiting for application to initialize..."
sleep 3

# Test health endpoint
echo ""
echo "🏥 Testing health endpoints..."
if curl -s http://localhost:8000/health > /dev/null; then
    echo "✅ Basic health check passed"
    curl -s http://localhost:8000/health | python3 -m json.tool
else
    echo "❌ Health check failed"
    echo "   The app might still be starting. Wait a moment and try:"
    echo "   curl http://localhost:8000/health"
fi

echo ""
if curl -s http://localhost:8000/health/db > /dev/null; then
    echo "✅ Database health check passed"
    curl -s http://localhost:8000/health/db | python3 -m json.tool
else
    echo "⚠️  Database health check failed"
    echo "   The database might still be initializing."
fi

echo ""
echo "=========================================="
echo "🎉 Stage 0 Setup Complete!"
echo "=========================================="
echo ""
echo "Your payment authorization simulator is running!"
echo ""
echo "📍 API: http://localhost:8000"
echo "📚 API Docs (Swagger): http://localhost:8000/docs"
echo "📖 API Docs (ReDoc): http://localhost:8000/redoc"
echo ""
echo "Useful commands:"
echo "  View logs:        docker compose logs -f"
echo "  Run tests:        docker compose exec app pytest"
echo "  Stop services:    docker compose down"
echo "  View help:        make help"
echo ""
echo "Next steps:"
echo "  1. Visit http://localhost:8000/docs to explore the API"
echo "  2. Run tests: docker compose exec app pytest -v"
echo "  3. Review README.md for detailed documentation"
echo "  4. Check SETUP_VERIFICATION.md for verification steps"
echo ""
