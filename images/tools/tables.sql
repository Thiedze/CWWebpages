-- Tables of the images site, to import once in phpMyAdmin. Generated from src/schema.
CREATE TABLE schema_version (version INT PRIMARY KEY) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
CREATE TABLE tickets (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  number_hash CHAR(64) NOT NULL UNIQUE,
  year_hash CHAR(64) NULL,
  order_id VARCHAR(40) NOT NULL DEFAULT '',
  category VARCHAR(190) NOT NULL DEFAULT '',
  cancelled TINYINT NOT NULL DEFAULT 0,
  blocked TINYINT NOT NULL DEFAULT 0,
  reporting_disabled TINYINT NOT NULL DEFAULT 0,
  no_photos TINYINT NOT NULL DEFAULT 0,
  wrong_years TINYINT UNSIGNED NOT NULL DEFAULT 0,
  locked_until DATETIME NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE team (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(60) NOT NULL UNIQUE,
  ticket_id INT UNSIGNED NULL,
  password_hash VARCHAR(255) NOT NULL,
  expires_at DATETIME NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE people (
  owner VARCHAR(70) PRIMARY KEY,
  display_name VARCHAR(40) NOT NULL DEFAULT '',
  show_name TINYINT NOT NULL DEFAULT 1,
  checked_at DATETIME NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE sessions (
  token_hash CHAR(64) PRIMARY KEY,
  role ENUM('ticket','team','admin') NOT NULL,
  owner VARCHAR(70) NOT NULL,
  expires_at DATETIME NOT NULL,
  KEY (owner)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE photos (
  id CHAR(32) PRIMARY KEY,
  owner VARCHAR(70) NOT NULL,
  upload_hash CHAR(64) NOT NULL,
  status ENUM('waiting','approved','rejected','hidden') NOT NULL DEFAULT 'waiting',
  reason VARCHAR(20) NOT NULL DEFAULT '',
  best TINYINT NOT NULL DEFAULT 0,
  checked_after_report TINYINT NOT NULL DEFAULT 0,
  width SMALLINT UNSIGNED NOT NULL,
  height SMALLINT UNSIGNED NOT NULL,
  created_at DATETIME NOT NULL,
  decided_at DATETIME NULL,
  UNIQUE KEY (owner, upload_hash),
  KEY (status, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE reports (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  photo_id CHAR(32) NOT NULL,
  owner VARCHAR(70) NOT NULL,
  reason VARCHAR(20) NOT NULL,
  hid TINYINT NOT NULL,
  created_at DATETIME NOT NULL,
  result ENUM('open','kept','removed') NOT NULL DEFAULT 'open',
  UNIQUE KEY (photo_id, owner),
  KEY (owner, result)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE invites (
  token_hash CHAR(64) PRIMARY KEY,
  kind ENUM('team','login') NOT NULL,
  name VARCHAR(60) NOT NULL,
  ticket_id INT UNSIGNED NULL,
  expires_at DATETIME NOT NULL,
  used TINYINT NOT NULL DEFAULT 0
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE attempts (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  who CHAR(64) NOT NULL,
  created_at DATETIME NOT NULL,
  KEY (who, created_at),
  KEY (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE log (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  created_at DATETIME NOT NULL,
  owner VARCHAR(70) NOT NULL,
  action VARCHAR(30) NOT NULL,
  subject VARCHAR(70) NOT NULL DEFAULT ''
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
CREATE TABLE state (
  name VARCHAR(40) PRIMARY KEY,
  value VARCHAR(255) NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
INSERT INTO schema_version VALUES (1);
