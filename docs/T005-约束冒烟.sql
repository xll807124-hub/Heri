-- 在 psql 的 ON_ERROR_STOP=1 下执行；整段事务结束后回滚。
BEGIN;
\i T005-初版DDL.sql
INSERT INTO payment_intent (id,order_id,channel,merchant_trade_no,request_sha256,amount_fen,state)
VALUES ('00000000-0000-0000-0000-000000000001','00000000-0000-0000-0000-000000000010','wechat','trade-1',repeat('a',64),100,'unqualified');
DO $$ BEGIN
  BEGIN
    INSERT INTO payment_intent (id,order_id,channel,merchant_trade_no,request_sha256,amount_fen,state)
    VALUES ('00000000-0000-0000-0000-000000000002','00000000-0000-0000-0000-000000000010','wechat','trade-2',repeat('a',64),100,'unqualified');
    RAISE EXCEPTION 'duplicate order payment intent unexpectedly accepted';
  EXCEPTION WHEN unique_violation THEN NULL;
  END;
END $$;
INSERT INTO refund_obligation (id,order_id,kind,source_id,approved_fen,target_fen)
VALUES ('00000000-0000-0000-0000-000000000020','00000000-0000-0000-0000-000000000010','original_shipping','00000000-0000-0000-0000-000000000030',250,250);
INSERT INTO refund_attempt (id,obligation_id,channel,merchant_refund_no,request_sha256,amount_fen,state)
VALUES ('00000000-0000-0000-0000-000000000040','00000000-0000-0000-0000-000000000020','wechat','refund-1',repeat('b',64),100,'verifying');
DO $$ BEGIN
  BEGIN
    INSERT INTO refund_attempt (id,obligation_id,channel,merchant_refund_no,request_sha256,amount_fen,state)
    VALUES ('00000000-0000-0000-0000-000000000041','00000000-0000-0000-0000-000000000020','wechat','refund-2',repeat('b',64),50,'unqualified');
    RAISE EXCEPTION 'second live refund attempt unexpectedly accepted';
  EXCEPTION WHEN unique_violation THEN NULL;
  END;
END $$;
UPDATE refund_obligation SET target_fen=50 WHERE id='00000000-0000-0000-0000-000000000020';
INSERT INTO transaction_outbox (event_id,source_module,source_id,source_version,event_type,business_key,payload)
VALUES ('00000000-0000-0000-0000-000000000050','payment','intent-1',1,'payment.confirmed','trade-1','{}');
INSERT INTO transaction_inbox (consumer,event_id,source_version)
VALUES ('invoice','00000000-0000-0000-0000-000000000050',1);
DO $$ BEGIN
  BEGIN
    INSERT INTO transaction_inbox (consumer,event_id,source_version)
    VALUES ('invoice','00000000-0000-0000-0000-000000000050',1);
    RAISE EXCEPTION 'duplicate event consumption unexpectedly accepted';
  EXCEPTION WHEN unique_violation THEN NULL;
  END;
END $$;
ROLLBACK;
