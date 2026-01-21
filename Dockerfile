FROM python:3.12-slim

WORKDIR /app

# Install system dependencies for SSH connections
RUN apt-get update && apt-get install -y --no-install-recommends \
    openssh-client \
    && rm -rf /var/lib/apt/lists/*

# Copy project files
COPY pyproject.toml README.md ./
COPY src/ src/
COPY config/ config/

# Install the package
RUN pip install --no-cache-dir .

# Default environment variables (override at runtime)
ENV NETMIKO_USERNAME=""
ENV NETMIKO_PASSWORD=""
ENV NETMIKO_SECRET=""

# Expose port for HTTP transport
EXPOSE 8339

# Run with streamable HTTP transport by default
ENTRYPOINT ["python", "-m", "netmiko_mcp"]
CMD ["--transport", "streamable-http", "--host", "0.0.0.0", "--port", "8339"]
