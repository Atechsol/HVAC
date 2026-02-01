#!/bin/bash
set -e

# Wait for MongoDB to be ready
echo "Waiting for MongoDB to be ready..."
while ! nc -z mongodb 27017; do
  sleep 1
done
echo "MongoDB is ready!"

# Run database migrations or setup if needed
echo "Running database setup..."

# Start the application
echo "Starting application..."
exec "$@"