#!/bin/bash
# Quick setup script for testing environment

set -e  # Exit on error

echo "🔧 Setting up test environment..."

# Check if we're in the right directory
if [ ! -f "demo.py" ]; then
    echo "❌ Error: Please run this script from the payment_system directory"
    exit 1
fi

# Create virtual environment if it doesn't exist
if [ ! -d "venv" ]; then
    echo "📦 Creating virtual environment..."
    python3 -m venv venv
    echo "✓ Virtual environment created"
else
    echo "✓ Virtual environment already exists"
fi

# Activate virtual environment
echo "🔌 Activating virtual environment..."
source venv/bin/activate

# Install dependencies
echo "📥 Installing dependencies..."
pip install -q sqlalchemy alembic asyncpg psycopg2-binary pytest python-dateutil

# Verify installations
echo ""
echo "✅ Verification:"
python -c "import sqlalchemy; print(f'  SQLAlchemy: {sqlalchemy.__version__}')"
python -c "import alembic; print('  Alembic: OK')"
python -c "import asyncpg; print('  asyncpg: OK')"
python -c "import pytest; print('  pytest: OK')"

echo ""
echo "✅ Setup complete!"
echo ""
echo "To activate the virtual environment in your current shell:"
echo "  source venv/bin/activate"
echo ""
echo "Then run tests from MANUAL_TESTING_GUIDE.md"
