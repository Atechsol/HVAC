#!/bin/bash

# Docker management script for WorkNext Backend

set -e

DOCKER_DIR="docker"
COMPOSE_FILE="$DOCKER_DIR/docker-compose.yml"
PROD_COMPOSE_FILE="$DOCKER_DIR/docker-compose.prod.yml"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Helper functions
log_info() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

log_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check if Docker is running
check_docker() {
    if ! docker info > /dev/null 2>&1; then
        log_error "Docker is not running. Please start Docker first."
        exit 1
    fi
}

# Development commands
dev_up() {
    log_info "Starting development environment..."
    check_docker
    cd "$DOCKER_DIR"
    docker-compose up --build
}

dev_down() {
    log_info "Stopping development environment..."
    cd "$DOCKER_DIR"
    docker-compose down
}

dev_logs() {
    log_info "Showing development logs..."
    cd "$DOCKER_DIR"
    docker-compose logs -f
}

dev_shell() {
    log_info "Opening shell in app container..."
    cd "$DOCKER_DIR"
    docker-compose exec app bash
}

# Production commands
prod_up() {
    log_info "Starting production environment..."
    check_docker
    cd "$DOCKER_DIR"
    docker-compose -f docker-compose.prod.yml up --build -d
}

prod_down() {
    log_info "Stopping production environment..."
    cd "$DOCKER_DIR"
    docker-compose -f docker-compose.prod.yml down
}

prod_logs() {
    log_info "Showing production logs..."
    cd "$DOCKER_DIR"
    docker-compose -f docker-compose.prod.yml logs -f
}

# Utility commands
clean() {
    log_warning "Cleaning up Docker resources..."
    cd "$DOCKER_DIR"
    docker-compose down -v --remove-orphans
    docker-compose -f docker-compose.prod.yml down -v --remove-orphans
    docker system prune -f
    log_success "Cleanup completed"
}

build() {
    log_info "Building Docker images..."
    check_docker
    cd "$DOCKER_DIR"
    docker-compose build --no-cache
    docker-compose -f docker-compose.prod.yml build --no-cache
    log_success "Build completed"
}

# Main script logic
case "${1:-help}" in
    "dev-up")
        dev_up
        ;;
    "dev-down")
        dev_down
        ;;
    "dev-logs")
        dev_logs
        ;;
    "dev-shell")
        dev_shell
        ;;
    "prod-up")
        prod_up
        ;;
    "prod-down")
        prod_down
        ;;
    "prod-logs")
        prod_logs
        ;;
    "build")
        build
        ;;
    "clean")
        clean
        ;;
    "help"|*)
        echo "WorkNext Backend Docker Management Script"
        echo ""
        echo "Development Commands:"
        echo "  ./docker/manage.sh dev-up      Start development environment"
        echo "  ./docker/manage.sh dev-down    Stop development environment"
        echo "  ./docker/manage.sh dev-logs    Show development logs"
        echo "  ./docker/manage.sh dev-shell   Open shell in app container"
        echo ""
        echo "Production Commands:"
        echo "  ./docker/manage.sh prod-up     Start production environment"
        echo "  ./docker/manage.sh prod-down   Stop production environment"
        echo "  ./docker/manage.sh prod-logs   Show production logs"
        echo ""
        echo "Utility Commands:"
        echo "  ./docker/manage.sh build       Build all Docker images"
        echo "  ./docker/manage.sh clean       Clean up Docker resources"
        echo "  ./docker/manage.sh help        Show this help message"
        echo ""
        echo "Examples:"
        echo "  ./docker/manage.sh dev-up"
        echo "  ./docker/manage.sh prod-up"
        ;;
esac