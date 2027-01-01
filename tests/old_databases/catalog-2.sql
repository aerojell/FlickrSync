PRAGMA auto_vacuum = 2;
PRAGMA application_id = 1179407193;
PRAGMA user_version = 2;
BEGIN TRANSACTION;
CREATE TABLE aliases (id INTEGER NOT NULL, taken INTEGER, title TEXT, seen_t INTEGER NOT NULL);
INSERT INTO "aliases" VALUES(1,11,'title1',31);
INSERT INTO "aliases" VALUES(2,12,'title2',32);
CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
INSERT INTO "meta" VALUES('key1','value1');
INSERT INTO "meta" VALUES('key2','value2');
CREATE TABLE photos (
  id INTEGER PRIMARY KEY, media INTEGER NOT NULL, taken INTEGER, taken_gran INTEGER, uploaded INTEGER NOT NULL,
  width INTEGER, height INTEGER, format TEXT, title TEXT, server TEXT, osecret TEXT, sha1 BLOB, by TEXT, secret TEXT
);
INSERT INTO "photos" VALUES(1,11,21,31,41,51,61,'format1','title1','server1','osecret1',X'6F6F6F6F6F6F6F6F6F6F6F6F6F6F6F6F6F6F6F6F','by1','secret1');
INSERT INTO "photos" VALUES(2,12,22,32,42,52,62,'format2','title2','server2','osecret2',X'7070707070707070707070707070707070707070','by2','secret2');
CREATE TABLE tombstones (
  id INTEGER PRIMARY KEY, deleted_t INTEGER NOT NULL, source TEXT NOT NULL,
  media INTEGER, taken INTEGER, width INTEGER, height INTEGER, format TEXT, title TEXT, size INTEGER, sha1 BLOB
);
INSERT INTO "tombstones" VALUES(1,11,'source1',31,41,51,61,'format1','title1',91,X'6565656565656565656565656565656565656565');
INSERT INTO "tombstones" VALUES(2,12,'source2',32,42,52,62,'format2','title2',92,X'6666666666666666666666666666666666666666');
CREATE INDEX photos_taken ON photos (taken);
CREATE INDEX photos_title ON photos (title COLLATE NOCASE);
CREATE INDEX photos_sha1 ON photos (sha1) WHERE sha1 IS NOT NULL;
CREATE INDEX tombstones_taken ON tombstones (taken);
CREATE INDEX tombstones_title ON tombstones (title COLLATE NOCASE);
CREATE INDEX tombstones_sha1 ON tombstones (sha1) WHERE sha1 IS NOT NULL;
CREATE INDEX aliases_id ON aliases (id);
CREATE INDEX aliases_taken ON aliases (taken);
CREATE INDEX aliases_title ON aliases (title COLLATE NOCASE);
COMMIT;
