-- 회원 테이블 (FW_07 / FW_13 member 구조 + JWT Refresh Token 보관)
CREATE TABLE IF NOT EXISTS member (
    mno         INT          NOT NULL AUTO_INCREMENT,
    name        VARCHAR(50)  NOT NULL,
    email       VARCHAR(100) NOT NULL,
    password    VARCHAR(200) NOT NULL,
    role        VARCHAR(20)  NOT NULL DEFAULT 'USER',
    refresh     VARCHAR(500) NULL,
    created_at  VARCHAR(40)  NOT NULL,
    PRIMARY KEY (mno),
    UNIQUE KEY uk_member_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 송금 계획 테이블 (회원 1 : 계획 N, 낙관적 잠금 version)
CREATE TABLE IF NOT EXISTS plans (
    id          BIGINT       NOT NULL AUTO_INCREMENT,
    mno         INT          NOT NULL,
    title       VARCHAR(100) NOT NULL,
    symbol      VARCHAR(20)  NOT NULL,
    direction   VARCHAR(20)  NOT NULL CHECK (direction IN ('to_foreign', 'to_domestic')),
    amount_krw  BIGINT       NULL,
    plan_date   VARCHAR(10)  NOT NULL,              -- YYYY-MM-DD
    start_time  VARCHAR(5)   NOT NULL,              -- HH:MM
    end_time    VARCHAR(5)   NOT NULL,              -- HH:MM
    premium_pct DOUBLE       NULL,
    memo        VARCHAR(500) NULL,
    version     INT          NOT NULL DEFAULT 0,    -- 낙관적 잠금
    created_at  VARCHAR(40)  NOT NULL,
    updated_at  VARCHAR(40)  NOT NULL,
    PRIMARY KEY (id),
    INDEX idx_plans_mno_date (mno, plan_date, start_time),
    INDEX idx_plans_symbol (symbol),
    CONSTRAINT fk_plans_member FOREIGN KEY (mno) REFERENCES member (mno) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Spring AI JDBC 대화 메모리 테이블 (세션별 대화 맥락 영속화, 재기동 시 기존 이력 보존)
CREATE TABLE IF NOT EXISTS SPRING_AI_CHAT_MEMORY (
    conversation_id VARCHAR(255) NOT NULL,
    sequence_id     BIGINT       NOT NULL,
    type            VARCHAR(50)  NOT NULL,
    content         TEXT         NOT NULL,
    metadata        JSON,
    timestamp       TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (conversation_id, sequence_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
