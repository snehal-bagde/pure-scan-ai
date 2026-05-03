#!/usr/bin/env bash
# Creates required Kafka topics inside the running purescan-kafka container.
# Run after: docker compose -f infra/docker-compose.yml up -d

set -e

KAFKA_CONTAINER="purescan-kafka"
BOOTSTRAP="localhost:9092"
PARTITIONS=3
REPLICATION=1

echo "Waiting for Kafka to be ready..."
until docker exec "$KAFKA_CONTAINER" kafka-broker-api-versions --bootstrap-server "$BOOTSTRAP" &>/dev/null; do
  sleep 2
done
echo "Kafka is ready."

create_topic() {
  local topic=$1
  echo "Creating topic: $topic"
  docker exec "$KAFKA_CONTAINER" kafka-topics \
    --bootstrap-server "$BOOTSTRAP" \
    --create \
    --if-not-exists \
    --topic "$topic" \
    --partitions "$PARTITIONS" \
    --replication-factor "$REPLICATION"
}

create_topic "image_analysis_queue"
create_topic "analysis_ready_queue"

echo ""
echo "All topics created. Current topics:"
docker exec "$KAFKA_CONTAINER" kafka-topics --bootstrap-server "$BOOTSTRAP" --list
