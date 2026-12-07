CREATE TYPE "Sample_row" AS (
  "timestamp_ms" bigint,
  "current_amps" double precision
);

CREATE TABLE "ChargeReading" (
  "volts" integer NULL,
  "tags" text[] NOT NULL,
  "readings" "Sample_row"[] NOT NULL
);
