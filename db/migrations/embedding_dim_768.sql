-- Native 768-dim embeddings for EMBEDDINGS_PROVIDER=hf (e.g. NeuML/pubmedbert-base-embeddings).
--
-- Use this only if you do NOT want zero-padding to the shipped VECTOR(1536). Also set
--   EMBEDDING_DIM=768  HF_EMBEDDING_PAD=false
-- in the API environment.
--
-- DESTRUCTIVE: vectors from another model live in a different space and cannot be
-- converted, so existing rows are deleted and must be re-embedded (re-run retrieval).
-- Apply by hand:  psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f db/migrations/embedding_dim_768.sql
--
-- Rollback: run the same file with 768 replaced by 1536 (again deletes rows).

BEGIN;
TRUNCATE embeddings;
ALTER TABLE embeddings ALTER COLUMN embedding TYPE VECTOR(768);
COMMIT;
