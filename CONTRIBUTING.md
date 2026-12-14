# Contributing to CloudPulse AI

Thank you for considering contributing to CloudPulse AI! This guide will help you get started.

## Development Setup

1. **Fork & Clone**
   ```bash
   git clone https://github.com/yourusername/cloudpulse-ai.git
   cd cloudpulse-ai
   ```

2. **Set up environment**
   ```bash
   cp .env.example .env
   # Edit .env with your configuration
   ```

3. **Start services**
   ```bash
   docker compose up --build -d --wait
   ```

## Branch Naming

- `feature/` — New features (e.g., `feature/cost-dashboard`)
- `fix/` — Bug fixes (e.g., `fix/websocket-reconnect`)
- `docs/` — Documentation changes
- `refactor/` — Code restructuring

## Commit Messages

Use [Conventional Commits](https://www.conventionalcommits.org/):

```
feat: add cost optimization recommendation engine
fix: resolve WebSocket disconnection on idle timeout
docs: update API reference for prediction endpoints
refactor: extract feature engineering into separate module
test: add unit tests for anomaly detection
```

## Pull Request Process

1. Create a feature branch from `main`
2. Make your changes with clear, focused commits
3. Write/update tests for your changes
4. Run `python -m pytest tests/` from the repository root. The README describes how to enable the Redis and TimescaleDB integration test.
5. Update documentation if needed
6. Open a PR with a clear description of what and why

## Code Style

- **Python**: Follow PEP 8, use type hints, format with `black`
- **TypeScript**: Follow ESLint config, use strict mode
- **Commits**: Use conventional commit messages

## Project Structure

See [README.md](./README.md#project-structure) for the full directory layout.

## Questions?

Open an issue with the `question` label and we'll get back to you.
