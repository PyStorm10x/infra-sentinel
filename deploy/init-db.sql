-- Скрипт первичной инициализации базы данных.
--
-- Когда выполняется: Docker образ PostgreSQL автоматически запускает все
-- файлы из каталога /docker-entrypoint-initdb.d при ПЕРВОМ создании тома.
-- При последующих перезапусках скрипт не выполняется — том уже существует.
--
-- Если нужно применить изменения к уже существующей базе, запускайте их
-- вручную через pgAdmin (http://localhost:5050) или psql.
--
-- Все инструкции написаны с IF NOT EXISTS, поэтому повторное выполнение
-- безопасно и ничего не перезапишет.

-- Подключаем расширение TimescaleDB. Оно добавляет PostgreSQL поддержку
-- гипертаблиц — таблиц, которые автоматически разбиваются по времени.
CREATE EXTENSION IF NOT EXISTS timescaledb;

-- ─── Гипертаблица метрик ───
-- TimescaleDB требует, чтобы колонка партиционирования входила в каждый
-- уникальный индекс и в первичный ключ. Отсюда составной PRIMARY KEY (id, timestamp)
-- вместо обычного PRIMARY KEY (id).
CREATE TABLE IF NOT EXISTS metrics (
    id          SERIAL NOT NULL,
    timestamp   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    metric_name VARCHAR(128) NOT NULL,
    value       DOUBLE PRECISION NOT NULL,
    host        VARCHAR(255) NOT NULL DEFAULT 'localhost',
    labels      JSONB NOT NULL DEFAULT '{}',
    collected_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (id, timestamp)
);

-- Превращаем обычную таблицу в гипертаблицу по колонке timestamp.
--
-- migrate_data => TRUE обязательно: на уже непустом томе вызов без этого
-- параметра падает с ошибкой «table is not empty» и обрывает выполнение всего
-- скрипта — остальные таблицы не создадутся.
SELECT create_hypertable('metrics', 'timestamp', if_not_exists => TRUE, migrate_data => TRUE);

-- Индекс на партиционированной таблице обязан включать колонку партиционирования,
-- иначе TimescaleDB отклонит его с «cannot create a unique index without the column».
CREATE INDEX IF NOT EXISTS idx_metrics_name_time ON metrics (metric_name, timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_metrics_host ON metrics (host, timestamp DESC);

-- ─── События безопасности ───
-- Разобранные строки системного лога: неудачные входы, вызовы sudo.
CREATE TABLE IF NOT EXISTS security_events (
    id          SERIAL PRIMARY KEY,
    timestamp   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    source_ip   INET,
    event_type  VARCHAR(64) NOT NULL,
    -- Кавычки обязательны: user — зарезервированное слово в SQL.
    -- Без них PostgreSQL воспринимает имя колонки как ключевое слово и
    -- выдаёт синтаксическую ошибку.
    "user"      VARCHAR(128),
    raw_log     TEXT NOT NULL,
    severity    VARCHAR(16) NOT NULL DEFAULT 'INFO',
    host        VARCHAR(255) NOT NULL DEFAULT 'localhost',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_security_events_type ON security_events (event_type);
CREATE INDEX IF NOT EXISTS idx_security_events_ip ON security_events (source_ip);
CREATE INDEX IF NOT EXISTS idx_security_events_severity ON security_events (severity);

-- ─── Аномалии ───
-- У metric_id нет внешнего ключа (FOREIGN KEY): первичный ключ таблицы metrics
-- составной (id, timestamp) из-за партиционирования TimescaleDB, а одноколоночный
-- внешний ключ на составной ключ ссылаться не может.
CREATE TABLE IF NOT EXISTS anomalies (
    id              SERIAL PRIMARY KEY,
    timestamp       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    metric_id       INTEGER,
    metric_name     VARCHAR(128),
    value           DOUBLE PRECISION,
    expected_value  DOUBLE PRECISION,
    score           DOUBLE PRECISION,
    host            VARCHAR(255) NOT NULL DEFAULT 'localhost',
    description     TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_anomalies_score ON anomalies (score DESC);
CREATE INDEX IF NOT EXISTS idx_anomalies_time ON anomalies (timestamp DESC);

-- ─── Инциденты ───
-- Итог анализа: событие из лога или аномалия, разобранные нейросетью.
CREATE TABLE IF NOT EXISTS incidents (
    id                  SERIAL PRIMARY KEY,
    timestamp           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    title               VARCHAR(512) NOT NULL,
    description         TEXT,
    incident_type       VARCHAR(128),
    severity            VARCHAR(16) NOT NULL DEFAULT 'LOW',
    mitre_technique_id  VARCHAR(32),
    recommended_action  TEXT,
    explanation         TEXT,
    status              VARCHAR(16) NOT NULL DEFAULT 'OPEN',
    raw_event_ids       INTEGER[] DEFAULT '{}',
    -- deprecated: первый элемент raw_event_ids, оставлен для обратной совместимости
    raw_event_id        INTEGER REFERENCES security_events(id),
    anomaly_id          INTEGER REFERENCES anomalies(id),
    acknowledged_at     TIMESTAMPTZ,
    acknowledged_by     VARCHAR(128),
    -- TRUE означает, что нейросеть была недоступна и инцидент собран
    -- запасным правилом, а не разбором модели.
    llm_fallback        BOOLEAN NOT NULL DEFAULT FALSE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_incidents_severity ON incidents (severity);
CREATE INDEX IF NOT EXISTS idx_incidents_status ON incidents (status);
CREATE INDEX IF NOT EXISTS idx_incidents_time ON incidents (timestamp DESC);

-- Расширение допустимых статусов инцидента (Phase 4.3).
ALTER TABLE incidents DROP CONSTRAINT IF EXISTS incidents_status_check;
ALTER TABLE incidents ADD CONSTRAINT incidents_status_check
    CHECK (status IN ('OPEN', 'ACKNOWLEDGED', 'FALSE_POSITIVE'));

-- ─── Комментарии к инцидентам (Phase 4.5) ───
CREATE TABLE IF NOT EXISTS incident_comments (
    id          SERIAL PRIMARY KEY,
    incident_id INTEGER NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
    author      VARCHAR(128) NOT NULL DEFAULT 'web-ui',
    text        TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_incident_comments_incident ON incident_comments (incident_id);

-- ─── Справочник техник MITRE ATT&CK ───
--
-- Что это: публичный каталог приёмов атак. Каждая техника имеет идентификатор
-- (T1110) и относится к тактике — цели атакующего.
--
-- НАЗНАЧАТЕЛЬНО НА АНГЛИЙСКОМ: описания превращаются в эмбеддинги для
-- RAG-поиска, и перевод сузил бы векторное пространство без выигрыша
-- в качестве классификации.
--
-- ON CONFLICT DO NOTHING делает вставку идемпотентной: повторный запуск
-- не создаст дубликатов, а пропустит уже существующие записи.
CREATE TABLE IF NOT EXISTS mitre_techniques (
    technique_id    VARCHAR(32) PRIMARY KEY,
    technique_name  VARCHAR(255) NOT NULL,
    tactic          VARCHAR(128),
    description     TEXT NOT NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

INSERT INTO mitre_techniques (technique_id, technique_name, tactic, description) VALUES
('T1110', 'Brute Force', 'Credential Access', 'Adversaries may use brute force techniques to gain access to accounts when passwords are unknown or when password hashes are obtained. Without knowledge of the password for an account or hash, adversaries must employ brute force techniques such as guessing or generating likely combinations to gain access to accounts.'),
('T1078', 'Valid Accounts', 'Initial Access', 'Adversaries may obtain and abuse credentials of existing accounts as a means of gaining Initial Access, Persistence, Privilege Escalation, or Defense Evasion. Compromised credentials may be used to bypass access controls that are based on or restricted to known good entities.'),
('T1059', 'Command and Scripting Interpreter', 'Execution', 'Adversaries may leverage command and script interpreters to execute commands, scripts, or binaries. These interfaces and languages provide ways of executing native commands on systems compromised by adversaries.'),
('T1003', 'OS Credential Dumping', 'Credential Access', 'Adversaries may attempt to dump credentials stored in the Local Security Authority Subsystem Service (LSASS) memory. Credentials can then be used to perform Lateral Movement and access restricted information.'),
('T1053', 'Scheduled Task/Job', 'Persistence', 'Adversaries may schedule tasks to run on a recurring basis to maintain Persistence or execute system administration tasks.'),
('T1070', 'Indicator Removal', 'Defense Evasion', 'Adversaries may delete or modify logs to prevent detection of their malicious activities. This includes clearing system logs, removing event logs, or modifying log retention policies.'),
('T1548', 'Abuse Elevation Control Mechanism', 'Privilege Escalation', 'Adversaries may abuse existing elevation control mechanisms to circumvent some restrictions placed on users.'),
('T1027', 'Obfuscated Files or Information', 'Defense Evasion', 'Adversaries may obfuscate commands or files to make them harder to detect. Obfuscation is the act of deliberately transforming code or data to make it difficult for humans and automated tools to understand.'),
('T1048', 'Exfiltration Over Alternative Protocol', 'Exfiltration', 'Adversaries may steal data by exfiltrating it over a different protocol than that of the existing command and control channel.'),
('T1499', 'Endpoint Denial of Service', 'Impact', 'Adversaries may overload or otherwise slow down defenses on systems by launching persistent attacks, resulting in a Denial of Service condition.'),
('T1098', 'Account Manipulation', 'Persistence', 'Adversaries may manipulate accounts to maintain access to victim systems. Account manipulation may consist of any action which ensures adversary access to an account''s privileges and permissions.'),
('T1550', 'Use Alternate Authentication Material', 'Lateral Movement', 'Adversaries may use alternate authentication material such as password hashes, Kerberos tickets, and application access tokens in order to move laterally within an environment.'),
('T1105', 'Ingress Tool Transfer', 'Resource Development', 'Adversaries may transfer tools or other files from an external system into a compromised environment. Tools or files may be copied from an external adversary-controlled system to the victim network through the command and control channel or through alternate protocols.'),
('T1071', 'Application Layer Protocol', 'Command and Control', 'Adversaries may communicate using application layer protocols to avoid detection/network traffic analysis by blending in with existing traffic.'),
('T1021', 'Remote Services', 'Lateral Movement', 'Adversaries may remotely interact with compromised systems, which may be running Windows Remote Services, such as SMB, WinRM, and SSH, and other remote API.'),
('T1562', 'Impair Defenses', 'Defense Evasion', 'Adversaries may disable security tools in order to avoid possible detection of their malware/tools and activities.'),
('T1036', 'Masquerading', 'Defense Evasion', 'Adversaries may attempt to disguise names or locations to evade defences. Masquerading occurs when an adversary claims a particular entity is something else.'),
('T1543', 'Create or Modify System Process', 'Persistence', 'Adversaries may create, modify, or delete system processes that are automatically executed on system boot or startup.'),
('T1055', 'Process Injection', 'Privilege Escalation', 'Adversaries may inject malicious code into processes resident in memory. These malicious processes may gain access to credentials stored in memory.'),
('T1005', 'Data from Local System', 'Collection', 'Adversaries may search local system sources, such as file systems and configuration files or local databases, to find files of interest and sensitive data prior to Exfiltration.')
ON CONFLICT (technique_id) DO NOTHING;

CREATE INDEX IF NOT EXISTS idx_incidents_raw_event_ids ON incidents USING GIN (raw_event_ids);
