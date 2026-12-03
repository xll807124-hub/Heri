-- T005 PostgreSQL 设计草案；供后续业务模块迁移评审，不直接用于现有库。
-- 各表的唯一写入者见 T005-数据事务权限事件设计.md。
CREATE TABLE idempotency_record (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  actor_type text NOT NULL CHECK (actor_type IN ('consumer','employee','system')),
  actor_id text NOT NULL,
  operation text NOT NULL,
  idempotency_key text NOT NULL,
  request_sha256 char(64) NOT NULL,
  response_code integer,
  response_body jsonb,
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (actor_type, actor_id, operation, idempotency_key)
);

CREATE TABLE transaction_outbox (
  event_id uuid PRIMARY KEY,
  source_module text NOT NULL,
  source_id text NOT NULL,
  source_version bigint NOT NULL CHECK (source_version > 0),
  event_type text NOT NULL,
  business_key text NOT NULL,
  payload jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now(),
  available_at timestamptz NOT NULL DEFAULT now(),
  claimed_until timestamptz,
  attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
  delivered_at timestamptz,
  UNIQUE (source_module, source_id, source_version, event_type),
  UNIQUE (event_type, business_key)
);
CREATE INDEX transaction_outbox_pending ON transaction_outbox (available_at, created_at)
  WHERE delivered_at IS NULL;

CREATE TABLE transaction_inbox (
  consumer text NOT NULL,
  event_id uuid NOT NULL REFERENCES transaction_outbox(event_id),
  source_version bigint NOT NULL,
  processed_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (consumer, event_id)
);

CREATE TABLE audit_entry (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  actor_type text NOT NULL,
  actor_id text NOT NULL,
  action text NOT NULL,
  resource_type text NOT NULL,
  resource_id text NOT NULL,
  authorization_version bigint,
  decision text NOT NULL CHECK (decision IN ('allow','deny')),
  reason_code text,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE payment_intent (
  id uuid PRIMARY KEY,
  order_id uuid NOT NULL,
  channel text NOT NULL,
  merchant_trade_no text NOT NULL,
  request_sha256 char(64) NOT NULL,
  amount_fen bigint NOT NULL CHECK (amount_fen > 0),
  state text NOT NULL CHECK (state IN ('unqualified','may_have_sent','verifying','trusted_closed','confirmed_paid','conflict')),
  version bigint NOT NULL DEFAULT 1 CHECK (version > 0),
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (channel, merchant_trade_no),
  UNIQUE (order_id)
);
CREATE TABLE payment_fact (
  id uuid PRIMARY KEY,
  intent_id uuid NOT NULL REFERENCES payment_intent(id),
  order_id uuid NOT NULL,
  channel text NOT NULL,
  channel_trade_no text NOT NULL,
  paid_fen bigint NOT NULL CHECK (paid_fen > 0),
  verified_evidence_sha256 char(64) NOT NULL,
  paid_at timestamptz NOT NULL,
  UNIQUE (channel, channel_trade_no),
  UNIQUE (order_id)
);

CREATE TABLE item_claim (
  order_item_id uuid PRIMARY KEY,
  holder_type text NOT NULL CHECK (holder_type IN ('none','fulfillment','after_sale','dispute')),
  holder_id uuid,
  version bigint NOT NULL DEFAULT 1 CHECK (version > 0),
  CHECK ((holder_type = 'none') = (holder_id IS NULL))
);
CREATE TABLE inventory_restore (
  id uuid PRIMARY KEY,
  order_item_id uuid NOT NULL,
  restore_path text NOT NULL CHECK (restore_path IN ('unpaid_release','sold_not_handed_over','return_to_sellable')),
  quantity integer NOT NULL CHECK (quantity > 0),
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (order_item_id, restore_path)
);

CREATE TABLE refund_obligation (
  id uuid PRIMARY KEY,
  order_id uuid NOT NULL,
  kind text NOT NULL CHECK (kind IN ('item','original_shipping','return_shipping')),
  source_id uuid NOT NULL,
  approved_fen bigint NOT NULL CHECK (approved_fen >= 0),
  target_fen bigint NOT NULL CHECK (target_fen >= 0),
  paid_fen bigint NOT NULL DEFAULT 0 CHECK (paid_fen >= 0),
  reserved_fen bigint NOT NULL DEFAULT 0 CHECK (reserved_fen >= 0),
  version bigint NOT NULL DEFAULT 1 CHECK (version > 0),
  CHECK (target_fen <= approved_fen),
  CHECK (paid_fen + reserved_fen <= approved_fen),
  UNIQUE (kind, source_id)
);
CREATE TABLE refund_attempt (
  id uuid PRIMARY KEY,
  obligation_id uuid NOT NULL REFERENCES refund_obligation(id),
  channel text NOT NULL,
  merchant_refund_no text NOT NULL,
  request_sha256 char(64) NOT NULL,
  amount_fen bigint NOT NULL CHECK (amount_fen > 0),
  state text NOT NULL CHECK (state IN ('unqualified','may_have_sent','accepted','verifying','trusted_failed','confirmed_success','conflict')),
  evidence_sha256 char(64),
  created_at timestamptz NOT NULL DEFAULT now(),
  UNIQUE (channel, merchant_refund_no)
);
CREATE UNIQUE INDEX refund_one_live_attempt ON refund_attempt (obligation_id)
  WHERE state IN ('unqualified','may_have_sent','accepted','verifying','conflict');
CREATE TABLE refund_fact (
  id uuid PRIMARY KEY,
  attempt_id uuid NOT NULL UNIQUE REFERENCES refund_attempt(id),
  channel text NOT NULL,
  channel_refund_no text NOT NULL,
  succeeded_fen bigint NOT NULL CHECK (succeeded_fen > 0),
  verified_evidence_sha256 char(64) NOT NULL,
  succeeded_at timestamptz NOT NULL,
  UNIQUE (channel, channel_refund_no)
);

CREATE TABLE invoice_dispatch (
  id uuid PRIMARY KEY,
  invoice_request_id uuid NOT NULL,
  merchant_invoice_no text NOT NULL UNIQUE,
  reserved_fen bigint NOT NULL CHECK (reserved_fen > 0),
  state text NOT NULL CHECK (state IN ('reserved','may_have_sent','verifying','issued','trusted_failed','conflict')),
  evidence_sha256 char(64),
  UNIQUE (invoice_request_id)
);
CREATE TABLE invoice_red_notice (
  id uuid PRIMARY KEY,
  invoice_dispatch_id uuid NOT NULL REFERENCES invoice_dispatch(id),
  refund_fact_id uuid NOT NULL REFERENCES refund_fact(id),
  amount_fen bigint NOT NULL CHECK (amount_fen > 0),
  state text NOT NULL CHECK (state IN ('pending','may_have_sent','verifying','issued','conflict')),
  UNIQUE (invoice_dispatch_id, refund_fact_id)
);
