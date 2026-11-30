DROP TABLE IF EXISTS `be_read`;

CREATE TABLE `be_read` (
    `id` char(7) DEFAULT NULL,
    `timestamp` char(14) DEFAULT NULL,
    `aid` char(7) DEFAULT NULL,
    `readNum` int DEFAULT 0,
    `readUidList` text DEFAULT NULL,
    `commentNum` int DEFAULT 0,
    `commentUidList` text DEFAULT NULL,
    `agreeNum` int DEFAULT 0,
    `agreeUidList` text DEFAULT NULL,
    `shareNum` int DEFAULT 0,
    `shareUidList` text DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8;