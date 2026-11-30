DROP TABLE IF EXISTS `popular_rank`;

CREATE TABLE `popular_rank` (
    `id` char(7) DEFAULT NULL,
    `timestamp` char(14) DEFAULT NULL,
    `temporalGranularity` varchar(7) DEFAULT NULL,
    `articleAidList` TEXT DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8;