# Stage 0 Setup Verification Guide

This guide will help you verify that Stage 0 is correctly set up.

## Prerequisites Check

Before starting, ensure you have:

1. **Docker Desktop** installed and running
   ```bash
   docker --version
   docker compose version
   ```

2. **curl** or similar HTTP client (optional, for testing)
   ```bash
   curl --version
   ```

## Step-by-Step Verification

### 1. Start the Stack

```bash
# Option A: Using docker compose directly
docker compose up --build

# Option B: Using the Makefile
make up
```

Expected output:
- PostgreSQL container starts and becomes healthy
- Application container builds successfully
- Application connects to database
- No error messages in logs

### 2. Verify Containers are Running

```bash
docker compose ps
```

Expected output:
```
NAME                  IMAGE                    STATUS
payment_sim_app       payment_system-app       Up
payment_sim_db        postgres:15-alpine       Up (healthy)
```

### 3. Check Application Logs

```bash
# View all logs
docker compose logs

# View app logs only
docker compose logs app

# Follow logs in real-time
docker compose logs -f app
```

Expected in logs:
- "Starting payment authorization simulator"
- "Database connection initialized successfully"
- No error messages

### 4. Test Health Endpoints

```bash
# Basic health check
curl http://localhost:8000/health

# Expected response:
{
  "status": "healthy",
  "service": "payment-authorization-simulator",
  "version": "0.1.0"
}

# Database health check
curl http://localhost:8000/health/db

# Expected response:
{
  "status": "healthy",
  "database": "postgresql",
  "connected": true
}
```

### 5. Verify Request ID Tracing

```bash
# Send request with custom request ID
curl -H "X-Request-ID: test-123" http://localhost:8000/health -v
```

Expected:
- Response headers should include `x-request-id: test-123`
- Application logs should show the request ID

### 6. Access API Documentation

Open in your browser:
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

Expected:
- Interactive API documentation loads
- Health endpoints are listed
- You can execute test requests

### 7. Run Tests

```bash
# Run all tests
docker compose exec app pytest

# Run with verbose output
docker compose exec app pytest -v

# Run specific test
docker compose exec app pytest tests/test_health.py -v
```

Expected output:
```
tests/test_health.py::test_health_check PASSED
tests/test_health.py::test_database_health_check PASSED
tests/test_health.py::test_request_id_header PASSED

====== 3 passed in X.XXs ======
```

### 8. Verify Database Connectivity

```bash
# Connect to PostgreSQL
docker compose exec db psql -U postgres -d payment_sim

# Inside psql, run:
\dt    # List tables (should be empty for now)
\q     # Quit
```

### 9. Test Database Migrations

```bash
# Check current migration state
docker compose exec app alembic current

# View migration history
docker compose exec app alembic history
```

Expected:
- Alembic is configured correctly
- No errors about missing configuration

### 10. Verify Structured Logging

Check logs for JSON structure:

```bash
docker compose logs app | grep "payment-authorization-simulator"
```

Expected:
- Logs in JSON format with fields: timestamp, name, levelname, message, service
- Request IDs appear in logs when requests are made

## Common Issues and Solutions

### Issue: Port 8000 already in use

**Solution:**
```bash
# Stop the conflicting service, or change the port in docker-compose.yml
# Edit docker-compose.yml and change "8000:8000" to "8001:8000"
# Then access the app on http://localhost:8001
```

### Issue: Port 5432 already in use

**Solution:**
```bash
# If you have PostgreSQL running locally, either stop it or change the port
# Edit docker-compose.yml and change "5432:5432" to "5433:5432"
```

### Issue: Database connection fails

**Solution:**
```bash
# Check if database container is healthy
docker compose ps

# View database logs
docker compose logs db

# Restart the stack
docker compose down
docker compose up
```

### Issue: Tests fail with "database not found"

**Solution:**
```bash
# Create test database manually
docker compose exec db psql -U postgres -c "CREATE DATABASE payment_sim_test;"

# Run tests again
docker compose exec app pytest
```

### Issue: Module import errors

**Solution:**
```bash
# Ensure you're running commands from inside the container
docker compose exec app pytest

# Not from your host machine:
# pytest  # This won't work
```

## Success Criteria

Stage 0 is successfully set up when:

✅ Docker containers start without errors
✅ Health endpoints return 200 status
✅ Database health check shows connected=true
✅ All tests pass
✅ Logs are structured JSON with request IDs
✅ API documentation is accessible
✅ Database migrations are configured

## Next Steps

Once Stage 0 is verified:

1. Review the codebase structure in `README.md`
2. Familiarize yourself with the API documentation
3. Explore the code in `src/`, `api/`, and `db/`
4. Plan for Stage 1 implementation (transaction models and authorization logic)

## Cleanup

When done testing:

```bash
# Stop containers (keeps data)
docker compose down

# Stop and remove all data
docker compose down -v
```

---

**Stage 0 Complete!** You now have a production-ready foundation for the payment authorization simulator.
