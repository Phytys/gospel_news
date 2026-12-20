-- Gospel Lens / Thomas preflight. Use psql -X against an isolated restore
-- with a read-only role. Requires PostgreSQL 16, pgvector and the application
-- tables in public. This report never authorizes a release or changes any data.
-- Exit success means only that the report ran. Read every result.
-- Publisher https://www.luminescence-llc.net/gospels/thomas
-- HTML SHA-256 e779861de9f3fdb64263616ed5b3de3c3dd16114f6cb2712e5ab1c58bb85afd7
-- PR d3b549a and base 9f627cb, apps/api/app/ingest_pipeline.py.
-- Each digest covers normalized title + U+001F + normalized body in UTF-8.
-- Each legacy candidate was verified against the complete expected heading and
-- body. Number 113 includes trailing material and has no automatic candidate.
\set ON_ERROR_STOP on
\pset pager off
\pset null '(none)'
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL search_path = pg_catalog, public;
SET LOCAL lock_timeout = '2s';
SET LOCAL statement_timeout = '30s';
SET LOCAL idle_in_transaction_session_timeout = '60s';
SELECT current_setting('transaction_read_only') AS read_only,
       current_setting('transaction_isolation') AS isolation;

\echo '1. Number coverage. Only 114 active, distinct, in-range numbers with no other rows pass the count test.'
WITH t AS (SELECT * FROM public.source_texts WHERE tradition = 'thomas')
SELECT count(*) FILTER (WHERE is_active) AS active,
       count(*) FILTER (WHERE NOT is_active) AS inactive,
       count(DISTINCT saying_number) FILTER (WHERE is_active AND saying_number BETWEEN 1 AND 114) AS valid_distinct,
       count(*) FILTER (WHERE is_active AND (saying_number IS NULL OR saying_number NOT BETWEEN 1 AND 114)) AS invalid,
       ARRAY(SELECT n FROM generate_series(1,114) AS g(n)
             WHERE NOT EXISTS (SELECT 1 FROM t WHERE is_active AND saying_number = n)) AS missing,
       ARRAY(SELECT saying_number FROM t WHERE is_active GROUP BY saying_number HAVING count(*) > 1
             ORDER BY saying_number) AS duplicated
FROM t;

\echo '2. Exact signatures, including metadata. Every class except pinned_current requires investigation.'
WITH pinned(n, current_sha, old_sha, candidate) AS (VALUES
  (  1, 'b0ea5d81e37005f189b12721bbf7f887a684d322555611c59c7f5f0ac0815868', '404b065d0b8bb5afaca47e96fa025f0de41a84bd09ee0b7c3ff45940f8fc4a98', 2),
  (  2, 'bb761ed63e2ba069b6d9e1f52136f965e0d108d16a25526c867461ba82879f58', NULL, NULL),
  (  3, 'ce1f58f766d5b91a43fbb6de5f31e55b616fbc35dd628773f781432ad9830a7f', 'c96be3d215f8d6b65edfed83668ebd471a8ff1a3e653f23ba6bbff411bb0ec47', 4),
  (  4, '2c76e933f67ce57f96fc8867d2a9bbcf05aefefdb78b0ec3378a359bb5e25fdb', NULL, NULL),
  (  5, 'e3c5ff59d81151957e6afb4ecadd308f8a9beb8f94211045d1b14f15735b546b', 'daee6842d7933a7a2e4f717589b59b4dd6aaae9339ac8b75f46c9a359dcc9acf', 6),
  (  6, '77cb1cfba25a39e288a1f115061be4a63f391a5ffe3e56066f920ce440b55bed', NULL, NULL),
  (  7, 'caa2afe28ac73b10c6d7c9fa2cf7e4cbdb267aef860720492dd2ba14a3b49a3a', 'b56700e76c7f13821ee398b2d61efdbdae8f33512fd467ac71b0ef43ef6dfc83', 8),
  (  8, '188e87eee161f20d3f3d3e61b3a74aa9b735d33db4fbf55147ca9d7c0bf98c81', NULL, NULL),
  (  9, '261ecc7a813561d1d221c11dd47c3c4ff0442beff6e6268efeeef6eb309ec01c', '11fe71d71df2f963491629fdd734c2e55f2f43fce048e20e88de4816077c93dd', 10),
  ( 10, 'de80ed61a975dd1ef00b1a3c9bacc17ebe358cb2fc8d6354eedfe17068df1284', NULL, NULL),
  ( 11, '4f951a7beb66020edffe09fbf4818c0f82dbe70a6368e63bcadb55f6bbe81afe', '18573b5cd31ac9c8aee51eb1b17d106ef4f05ae88d45bb46ee2a8dee265de0fe', 12),
  ( 12, '018345b82f7ef874f3595005b30ebeab4de1ad73b19bc3d3194b825763ea6d17', NULL, NULL),
  ( 13, '58ce5fe02bf23eaa7299ef32f5044109dff0540660300c16bd6b814dcfe0d27a', '4ecedad9a4497281219b318eb6ad7225e815f7cba3b348b6492800f4795100a2', 14),
  ( 14, 'e3c7aaf5786d5848e0a6cf04a312e9fcbb4fe10b64e8cc7d07a303a25000d44d', NULL, NULL),
  ( 15, '0376491078df78028a26e8a8e88845eaf92a055ad6954e8c89ed6fe4808c4a5b', '244d4bf2566a51db527b2acbf790f77c0f3fc18328cefc5d144b03f7ecce4b20', 16),
  ( 16, 'e45386d58797e60d11bcc34508c0b782bd0cb0b6f2683f7a2e5dee0d54dca224', NULL, NULL),
  ( 17, '8b78fa3b4b3da8b400ac599790ddd878ed61a1d1fda1b8bd1b076287c2ed0525', '7166484bfcd8419fc244bb0b675bb60cdb78838606b0491c27ee26fe43fdb111', 18),
  ( 18, '1b72e01fe24a560b9bd9ec0ea397c801f81d40475d9714cbe6c5cd908d360321', NULL, NULL),
  ( 19, '0dac3df52e358422dc0162e7a173ef35332888e9c8e962e5940973ce9cfa8f2e', 'a827c4aaaaa1398d4e24f58ce82c9fe69a0fadfbb41cd187969468f0c0d5a8d6', 20),
  ( 20, '68dd5060aee9c5b726e32aedc4fa7e1b34a5e08b46bca533e566f39a665ce2c3', NULL, NULL),
  ( 21, '8ad571fe61310bc44779dc444964caf002eaad274ba77cd0d3db0f29242810c2', '3d565624b45f4237d3f555c39881c97898985cc47d873dfcaaa892b423737fd4', 22),
  ( 22, 'ff14a564226c3afac51d4205a93ffff0ca1342c1c29df561fa372b4e00aa218e', NULL, NULL),
  ( 23, 'c845ec5106e4c9af223089d639ae29b238dae7d8c16cb51cce5321f25c8ef26b', '121b708df64d78a2c05eb102f844ece1915a252d96419dd909113c79a6f65c50', 24),
  ( 24, '4e1160d7c0fc4ee3dbca0e6636d7bf257f1220bf7cffee0a5ef662e374e9e814', NULL, NULL),
  ( 25, 'f6097ede88136b347cf04c2e6a85c963a206a3d31a1b6f7c2a1641b1b710ed84', 'b08cd87c447f482a52d6d0a4ec9237e60bfee822a2132b2640a483b798e72d50', 26),
  ( 26, '2417a115f394703cdb4e215daf6a1a0270a947e3a25264dbc28fe5bb78faf4ec', NULL, NULL),
  ( 27, 'dda479d76b190c505c1a86349c95611738619aadaddc64d5fde45f6c776f616b', '7c4b6db3a4d8da85dc390e3ca36df0b63692ae8ae31621818ed7248cd1f4d9a6', 28),
  ( 28, '3cf69b5bdb9cc6b4b4ea2d536d27de6a0671ba3c5d9aa5d461fc8345ed516e88', NULL, NULL),
  ( 29, '93a8cc39c18e537d4b126cf3261ebd321f383cc03e046c9ab64572ab45d3e5f1', '53efb4c033622fe08ad165bf30b704d46cbeb2720423955520e1fc54b1560766', 30),
  ( 30, 'fd47b4b18213554f5c6376761942144687efdced692aa35d6cb78aa13e575f3d', NULL, NULL),
  ( 31, 'db3b2d35db10297efbd26513ce20b3d42cb168917f6ce9de2e8ab185e19211cf', 'eee27d26508ee9ca1d0c530f1df048ccba31da1c47e8fe2fbe0d4cb0bd7d201b', 32),
  ( 32, 'f6feca7260a8f5b8eff428130829aced9a66275a2187b64d56c923e53fd620c3', NULL, NULL),
  ( 33, '6867807f455d6abe157dae14d5e523e5481b79aba3eef772f3774ba1f06ef5d6', '81231d3560bc73e7c0a373eb83476f0bae4b54abab97acbc169692f695d46ba5', 34),
  ( 34, '5f1b540cdf164e3203ee5aea49f508a93e472342a6cc6996e57bbe9ebfecf07f', NULL, NULL),
  ( 35, 'f00f728e96f812d61e145507f16f2c0b2dad5ea9466fe3ba3a3515fde8490969', '2259ebe274c70512229f5b48ef4b388b1de72017b42bc0ec5aeab3f39de1e670', 36),
  ( 36, 'd308d2a683153a92f8950430705ac3b3e508a7fea7ac26b99398b2309fb12863', NULL, NULL),
  ( 37, 'ed1ac6390b34778f13432deb7d73fa5e964ef0b92d669c999d080c0d4ab48e76', '35b310b073fdc6458ef622eb343a3576ac93aa9b104f5d6443e2545833522ced', 38),
  ( 38, '6e67ac5da5773e3602bf55d2d38d175f42c15439921adf010167cec2990b9830', NULL, NULL),
  ( 39, '8a4ee667ba62aef794d5fb2cd04f14a02ecacc579f79c00b69305dbca08f67e3', '69ab1d8f38f243b435e13dfbd4b8272f9d04104b8cbb98aa2cc19890ed1a56c7', 40),
  ( 40, 'effcbb503c467d135e345b474f3494f3d6979b9d1eb3da8f5ec7f17617fd01f0', NULL, NULL),
  ( 41, 'fb1266c967d55dbe09e6482c5bbe05e7009688cf5ea28d1ef5f146b08511f997', 'fdb05884658d5294c2a4e229bc5933615cfa3451bb10db4f2dc7c11241d4b1c3', 42),
  ( 42, 'ebd160008acc8d546122987ee9d4e58197c3310cd8b258928bf008b05919c0cf', NULL, NULL),
  ( 43, '30c65e907208ff14a5634db9844c47cab03f55e41aa8a6d997c65bfc378c787a', 'a8d14edac199a1d319ad04f8d6d861539adfa2afd1b17e7c66e5cb77ecf19e10', 44),
  ( 44, 'dfd510f81472746ee53d5fa134a158e5b27161c760155efb5acdf5a9e5a71f3c', NULL, NULL),
  ( 45, '5e760c46815d891fb01a840443dc63e38a50d7e560714ef7f6123cf0fa334790', 'ad22fb762fcd8ca361048219509405d30b856bf8d30a8a06ebb9414210687bcf', 46),
  ( 46, '071ecf271e4e2c6a40e4ce6ececcf53cdf9c89f47e92850f6ec895bb26d43485', NULL, NULL),
  ( 47, '0b0583c96dae77e19c22ed880125a43ab1577d86c48da92cedac6adaef46dd79', '6816c2ad0ac2995ba5d2065fa157ee2c4862c65f2788e7048211b06be70dbca6', 48),
  ( 48, 'f1f406f7bd63f34c7038f2a59890357b35cc5a3b94e66734ed0d5ea7b1b1c307', NULL, NULL),
  ( 49, '7de9f825f83ba6fb01814595ba1e70af73610f1b49a74be0a9113539a7e0d65a', 'b3f415e802dcd04e7967478f20f36fb7a5436ca09cd0105b191ac18c99531f59', 50),
  ( 50, '9ae934b3caaa2bca08fba2a4fab181db2df8e98aac1ec914b861057bc872bcc6', NULL, NULL),
  ( 51, '9967a17f166db39062e7b716a10a3f7e7b0dd42c6632d853a114bbc3e11517b5', '5c7dd1cc31d3d2a0d73bc73205971b25dafded3f699136fe9b74d0dec9afe12b', 52),
  ( 52, '6b41c3ce81f9e5728665989ede2e3f6263016cd896c621ab04d2e659e7a9afac', NULL, NULL),
  ( 53, 'bbb629dd7cc9b6876334afab9ca6ffd66d2ca6ba9af106e07da33355432f4ac6', '21ceff6477cf624ac6e6393f9cbeb5701c84bb70ceff94138186e1933de7416a', 54),
  ( 54, '3410285fd7951adedb40ffd5413d82ffabb31c151597b1708e507d8ce098c2f1', NULL, NULL),
  ( 55, '0fff883b6870f5b5f2bbf133deff2ee95e68aa0a94a2b7fa43b6df83d7919cc0', 'c0e13def797fef2223e169a6a44b92f7fbda8f28ef5462e9f27ca1056fa16fc9', 56),
  ( 56, 'ee4992aa292f7e156d17887dd109e0e5d5b55bb9264a82cea838964cf1457d3d', NULL, NULL),
  ( 57, '4814118a4ace22667ad531933baee5b5b51e3b3ec52bd8ba881111fe98ff0ed0', 'd967631bc36f638eb3ab85ac9292a177c05f2f95aeca934dba1fd8209df72408', 58),
  ( 58, 'fcff038d2f5a19a89e901bbb68892f3f9585e8201fc550a6e2b9ffbf0257fefc', NULL, NULL),
  ( 59, '48419fc42b16ed5e38f7e122e87a0d7b78507e22fc10f71eaa8249a29f5550c7', 'c1d5e9ac0b094ff4aa2996990bfabc82f4cf77a431597d5fd24efcd429d8dd82', 60),
  ( 60, 'c360f6ca6341003b7d66dbe8267ec2c19b8e4af32fd75f304dd15a9393a524da', NULL, NULL),
  ( 61, '9d043c3c693a1ab5f48979d2447dae1ced3bd886b324f0611a7c9b7955e92381', 'd52df076acab1b59dd3489d828ef18dd8aa47e1a2d0a420bc0d1c27ce59b7b03', 62),
  ( 62, '3a17f21b4f39e43857f172cb3ab28614e1d28761d9462fbc96aba91406f3cde0', NULL, NULL),
  ( 63, '8ce82bcccb0383fc2459cf1f311021e7efadd1ae3bd2a1e39c873c1ef628120c', 'e54b90ec58511ce8f67c97e21f0fac950ffdb5b656341ebe7607ac26662e3cf6', 64),
  ( 64, 'c127c7b72bc483217130a5263fac2444f312939f4e193c078d1e338a2fe5a58f', NULL, NULL),
  ( 65, 'f4d74b3607a0618496e414b111d1b15ddf8f3026d18159a6b336bf460cfa819b', '84f9e63a97d26b051a2e7ab49a3ddebe30166d88be8a94198a5073a023ed3fed', 66),
  ( 66, 'a8ae4d5159d6d8a7f4628d8e9dc1c3411b9d1bdeac935f863bba8b3de863ab3a', NULL, NULL),
  ( 67, '03acb65eaec86e627f89f47231e4440b16ad4947528befbd7ff3aaedbc26dcee', '57d86aabbffbf43e7f497601dcd919c19ea65f720a32e772b2591cd29bb8bc5a', 68),
  ( 68, 'e2f8cb24d560361cf63f13b0e938f1c5d02599dde17ea29af68b90c23a1e7ab7', NULL, NULL),
  ( 69, '044005a87040e9c1bc3b896b428a21832efdcb46b2cbeeac0a804a968e01a684', '615bc364ec0304d06b7172b05e9a683c5a57b39b78c2b7cbde72dca09e3dd2f0', 70),
  ( 70, 'ec861a9fc434cb348229106ce3bebe3d5916b7df4a1a534e27ed709fd5f72272', NULL, NULL),
  ( 71, '8ecbc7206a27435846e3389dc00a2a19c2ce581ef9723a94bf451b3cf8315728', '42ffba814217c01591285abe8c2e36a81df63abff487de51ff377158f2938b4c', 72),
  ( 72, '0b90f5993b516b86b632514ccf22ea2eadaeb5e99a0bb1fe039ec2cd8ff92f5e', NULL, NULL),
  ( 73, '9db4d827bff6fce5ff982fe355517ce323d8b41bee44b72b74a718fa09659ec3', '3a6eaca5145ee56132a60f9af8d3b5f70042f90cbae7fb5fe6ff16423e4817e2', 74),
  ( 74, '4614c849b7cdca5a5b2625ebf94d68b57b84f72a1a8f54b7d00719c9b028c691', NULL, NULL),
  ( 75, 'ecf38229db53e757e65d942d1419e8ca7e115c7afcd529674f4e712313dd818f', '84b89b0464383e2183db6772c295a7ba975de093efe85225f1f3719a6ab1fe8c', 76),
  ( 76, '71a33a62559319fa0fca7fc82136df555afdb0960659b93dc11d5b870d605aa8', NULL, NULL),
  ( 77, '983b0f44381b72a43394f4b188a7e5fa0dd80385593f2f053de6633cd0189aa0', '7e8b97181e0190087a3c49878b3a14558ae3fce8c4c034e493c2c0bab346bc99', 78),
  ( 78, 'cecb012bb4551c6f4c760a226a7b4bf314f7482200b20c5a314689a3d97356d9', NULL, NULL),
  ( 79, 'da48948512958f46cd19fca66c56e16d567188f461885cdf7d9120f6a007223d', '2292e228bf8734fc5a86472603d0126958c6126c57abe23c219e27f81ac398a1', 80),
  ( 80, 'da5213bc5b552ca46f69e7beaeccff807612d49e3680c0c6714977be638bde97', NULL, NULL),
  ( 81, '92498cc9e9afe820754f5d758062d1291ccb2fed3c7ce89afe50f6eac7340b35', 'e57c052144e4f0bcc41d0400220e728bcd16ff362a438ef14e6064e6ebb38f6b', 82),
  ( 82, 'cb1c62dfcb436f045bf7a978dccee3fe8bc3ed8f51b24d4bafd7d58fb6cb135c', NULL, NULL),
  ( 83, 'f2dcbe778a380fccef9c1cf4b6228bf3e29f6b6894ee26337282e4c6f3d8c9ac', '404282afa033aeb0fb22bf719abf3536e447cef0fdffea2a1314f97a33f277a3', 84),
  ( 84, 'eae626f5298b976cda58d32e7aae1232a5a61bbd3d61a79bcee4ae3b4ac5b2ba', NULL, NULL),
  ( 85, 'e452f016878194617539de72869d439ea30f7385ccf226d7c89a1d2c1dd3b3cf', '5a6a14324d3e09e64f8747781bed7664b3b46dd06e37aab2520fe8d3f135b772', 86),
  ( 86, 'fa6c0ab354221c58862320242875c7714962955d55b099504446631875085879', NULL, NULL),
  ( 87, '01c1c40d54db97a516ae6fbef32846fc75f589ab5aafd20e1a80a3428fbf048d', 'ef767ad81025e714d50bf5a822b021caa4ee722852c25919e9b5d0f9b82b9c07', 88),
  ( 88, 'fdef2fbdce6b5a3180164012d2b93d99dd2fdeecd5b123d6e56e3e4caa7f5aaf', NULL, NULL),
  ( 89, 'cb7ff9a35c0a411f4baa47457756c1d853e0d79d7d2db610212605d32df866a8', '1f7001e09f433ac8a4905f2e78741750cac4e84ca2afaa5541ef356236989d02', 90),
  ( 90, 'ae4b8997db63ec6fb037b61369e7e2ed6d8ca3ad3c186031a925148a71c1656c', NULL, NULL),
  ( 91, '7d4346d385ddb9b330065c997fdbcb9a49f03a5a2b618fa781a03bda25e4d85e', '2ebcad41d992294f593c3f79f4ce134141a750e5c74fc5de3f3e7cec46d5fc6c', 92),
  ( 92, '9dff753d5e147c85f45409a07e2bfa761cee4b2f7f964c503875212ec00fa78d', NULL, NULL),
  ( 93, '044ab999c66d65890528e7d5c44e2063064ba03f59e3cf7ead981e996a0ef135', 'c8bee9bbe2725e6d41386bc0ce248693d5245f8da47ac5022b2889d1db00d363', 94),
  ( 94, '1cf23fa1267ddb741e021c8a222bf9d8986e8f69e09122163716065973cf45a5', NULL, NULL),
  ( 95, 'e4409c440adac8b4239056d145c72fd0e158abad40f3c35a945cffb45767d982', 'e16b35b74d71692703929477415526c05c66c9f97a50148327b8c40a77cc88fc', 96),
  ( 96, '05c52e27532f62a26b96ce64e6b0a00a06ea8781577dcca3d32ddcf2de0bb384', NULL, NULL),
  ( 97, '5f58bc54a72627196c00c66d1dc592a15df8022fcc95022738eee6b1ac19cb45', '371fc211ff0f577a139cc96876920a28b1c6aca22ca390c6c001f9d368439aa9', 98),
  ( 98, '13b89b6bef0821c54a34a6173cc72f22ae73266db7dcd70f2a48ffcb451b1955', NULL, NULL),
  ( 99, 'fca6a051d860198890102a06afec895633a582d537b5614bd461878d0b493b5e', '42b9b04472163f5a8c615952d9bace360bd3c4979c413bc46c3c036f93a44ba5', 100),
  (100, '813a776f96bf9b23579d55a2475e647b08369a0ea652b25352c5d6e6d5eb62b9', NULL, NULL),
  (101, 'a751e0436f36105717830e95dff048c021373012c0bff5662ca0f70d2716b35e', 'bab29abd5416b33b0e481914cd13ae64e223c5462630c8b7659b25aba85af69a', 102),
  (102, '98a3d253375db870f735185eee010ed6d9c4267e44f458f33478b5b8fa4d2849', NULL, NULL),
  (103, 'e19529b97cd0362b8ee58d5d5088629063451d91ee5819d2f9d285482ea29de1', 'd466781e5dca96ee3c41cda8bfce99cb66e054ff7410444556ea8d1a1820328a', 104),
  (104, 'cde23e0e9f92d065c611fc7eb9e9ee894f5cbdf55c643ddb10800a90cdfe26d2', NULL, NULL),
  (105, 'd2ffbbece84be3e3508b39774e74558f084e6e63fae80b5dd9f2c867f291aefa', '245f0a12418b92c7496895924432e2b781254f1268734944c8d072298693d4c8', 106),
  (106, '57d0624a54fe43d9ae9935a9e3cc5728d68ef3c9f140e2cb5a99d0e366054b5b', NULL, NULL),
  (107, '7efd18db1a792a12d5040501a9e05607bb247e044333db5d76e383245fca8377', 'ae356994a933a9305b332d19a716726fc67fdcdcd3c874ad7ecae2e5833e685f', 108),
  (108, 'aafb6a1cc135e6617ccd985aaa49b062245fdf0b9f804da5b71221a9cf0af6a8', NULL, NULL),
  (109, '2c5be195713f4a174e9b5303d7058c2f06588ca3a331cadef85478fe40a53cda', '60db45f7655450cfa3b59af66566e9b4d6b9edfccc0d0c34f65d329f7c3a4b20', 110),
  (110, '2998c1fe08ebc1ebf8d3ef85c1d3017879535224886b1eb3a7c4f7997ce5e9f3', NULL, NULL),
  (111, '320066985ef332ace0f48fd4b91e1064e35e1b1d1e553326823f7cebc2fb278d', '09bb6217257c5deb6fbe51418b2996fc90591d60f33fffb9bf638a88ae404f5f', 112),
  (112, 'afb5bd3d76f4c5f4c5110475009e37e06fe3cc14c4c47520e8ac4c5a39263065', NULL, NULL),
  (113, '5a9abbcd7d05ba153daca1426b68198cf155f82b8b94d21003617f644c31e67c', '41298e3091519390fc6a1bdda7a7f98ef1428a41de30ea5c37b8a24a1fd1ce2f', NULL),
  (114, 'f4c31d6332db354aaf4f48a33e3d89788cbdfaeac36061f3317d8628d84771dd', NULL, NULL)
), normalized AS (
 SELECT s.id, s.is_active, s.saying_number AS n, s.ref_label, s.sort_key, s.book, s.chunk_type, s.source_translation,
        s.plain_gloss IS NOT NULL OR s.theme_tags IS DISTINCT FROM '[]'::jsonb AS has_annotations,
        encode(sha256(convert_to(
          btrim(regexp_replace(coalesce(s.title,''),'[[:space:]]+',' ','g')) || chr(31) ||
          btrim(regexp_replace(s.text,'[[:space:]]+',' ','g')), 'UTF8')), 'hex') AS digest
 FROM public.source_texts s WHERE s.tradition = 'thomas'
), classified AS (
 SELECT t.*,
        CASE WHEN p.n IS NULL THEN 'unknown_number'
             WHEN t.ref_label IS DISTINCT FROM 'Thomas ' || p.n
               OR t.sort_key IS DISTINCT FROM 'thomas/Thomas/Thomas ' || p.n
               OR t.book IS DISTINCT FROM 'Thomas' OR t.chunk_type IS DISTINCT FROM 'saying'
               OR t.source_translation IS DISTINCT FROM 'Mark M. Mattison (Gospel of Thomas, noncanonical source text)'
               THEN 'metadata_mismatch'
             WHEN t.digest = p.current_sha THEN 'pinned_current'
             WHEN t.digest = p.old_sha AND p.candidate IS NULL THEN 'manual_trailing_notes'
             WHEN t.digest = p.old_sha THEN 'legacy_exact_heading_body'
             ELSE 'unrecognized_text_or_title' END AS status,
        CASE WHEN t.digest = p.old_sha THEN p.candidate END AS candidate
 FROM normalized t LEFT JOIN pinned p USING (n)
), days AS (
 SELECT thomas_source_text_id AS id, count(*) AS entries, count(*) FILTER (WHERE is_published) AS published
 FROM public.daily_entries GROUP BY 1
), asks AS (
 SELECT selected_thomas_id AS id, count(*) AS sessions, count(*) FILTER (WHERE is_saved) AS saved
 FROM public.user_sessions_ask GROUP BY 1
), hist AS (
 SELECT thomas_id AS id, count(*) AS selections FROM public.daily_selection_history GROUP BY 1
)
SELECT c.is_active, c.status, count(*) AS sayings,
       count(*) FILTER (WHERE c.has_annotations) AS annotated,
       coalesce(sum(d.entries),0) AS days, coalesce(sum(d.published),0) AS published,
       coalesce(sum(a.sessions),0) AS asks, coalesce(sum(a.saved),0) AS saved,
       coalesce(sum(h.selections),0) AS history,
       CASE WHEN c.status <> 'pinned_current' THEN
         string_agg(coalesce(c.n::text,'?') ||
                    CASE WHEN c.status='legacy_exact_heading_body' THEN '->' || c.candidate ELSE '' END,
                    ', ' ORDER BY c.n) END AS old_labels_and_review_candidates
FROM classified c LEFT JOIN days d USING (id) LEFT JOIN asks a USING (id) LEFT JOIN hist h USING (id)
GROUP BY c.is_active, c.status ORDER BY c.is_active DESC, c.status;

\echo '3. Archive and indirect links. Compare totals to the baseline and investigate missing or wrong targets.'
WITH t AS (SELECT id FROM public.source_texts WHERE tradition='thomas' AND is_active),
     c AS (SELECT id FROM public.source_texts WHERE tradition='canonical' AND is_active)
SELECT 'daily_entries' AS item, count(*) AS total,
       count(*) FILTER (WHERE t.id IS NULL OR c.id IS NULL) AS suspect
FROM public.daily_entries d LEFT JOIN t ON t.id=d.thomas_source_text_id LEFT JOIN c ON c.id=d.canonical_source_text_id
UNION ALL
SELECT 'daily_selection_history', count(*), count(*) FILTER (WHERE t.id IS NULL OR c.id IS NULL)
FROM public.daily_selection_history h LEFT JOIN t ON t.id=h.thomas_id LEFT JOIN c ON c.id=h.canonical_id
UNION ALL
SELECT 'ask_thomas_links', count(*), count(*) FILTER (WHERE t.id IS NULL)
FROM public.user_sessions_ask a LEFT JOIN t ON t.id=a.selected_thomas_id WHERE a.selected_thomas_id IS NOT NULL
UNION ALL
SELECT 'non_array_ask_relations', count(*), count(*) FILTER (WHERE jsonb_typeof(a.relations)<>'array')
FROM public.user_sessions_ask a WHERE a.relations IS NOT NULL
UNION ALL
SELECT 'ask_relation_items', count(*), count(*) FILTER (WHERE s.id IS NULL OR NOT s.is_active OR
       (s.tradition='thomas' AND s.id IS DISTINCT FROM a.selected_thomas_id))
FROM public.user_sessions_ask a
CROSS JOIN LATERAL jsonb_array_elements(CASE WHEN jsonb_typeof(a.relations)='array' THEN a.relations ELSE '[]'::jsonb END) j(v)
LEFT JOIN public.source_texts s ON s.id::text=lower(j.v->>'id')
UNION ALL
SELECT 'notes_on_days', count(*), count(*) FILTER (WHERE d.id IS NULL)
FROM public.user_notes n LEFT JOIN public.daily_entries d ON d.id=n.daily_entry_id WHERE n.daily_entry_id IS NOT NULL
UNION ALL
SELECT 'notes_on_sessions', count(*), count(*) FILTER (WHERE a.id IS NULL)
FROM public.user_notes n LEFT JOIN public.user_sessions_ask a ON a.id=n.session_id WHERE n.session_id IS NOT NULL;

SELECT to_regclass('public.daily_supplements') IS NOT NULL AS supplements_exist \gset
\if :supplements_exist
 SELECT count(*) AS published, count(*) FILTER (WHERE x.daily_entry_id IS NULL) AS without_supplement
 FROM public.daily_entries d LEFT JOIN public.daily_supplements x ON x.daily_entry_id=d.id WHERE d.is_published;
\else
 SELECT count(*) AS published_before_supplements FROM public.daily_entries WHERE is_published;
\endif

\echo '4. Match the exact configured embedding model, dimensions and version to active counts below.'
SELECT s.tradition, s.is_active, e.embedding_model, e.embedding_dim, e.embedding_version,
       count(*) AS vectors, count(DISTINCT e.source_text_id) AS distinct_sources,
       count(*) FILTER (WHERE public.vector_dims(e.embedding) <> e.embedding_dim) AS wrong_dimensions
FROM public.text_embeddings e JOIN public.source_texts s ON s.id=e.source_text_id
GROUP BY 1,2,3,4,5 ORDER BY 1,2,3,4,5;
\echo '5. Expect a single umap_v1 point for each active source and none for inactive rows.'
SELECT s.tradition, s.is_active, count(DISTINCT s.id) AS sources, count(m.id) AS points,
       count(*) FILTER (WHERE m.id IS NULL) AS without_point,
       count(*) FILTER (WHERE m.x::text IN ('NaN','Infinity','-Infinity') OR
                              m.y::text IN ('NaN','Infinity','-Infinity')) AS nonfinite
FROM public.source_texts s LEFT JOIN public.map_points m ON m.source_text_id=s.id AND m.projection_name='umap_v1'
GROUP BY 1,2 ORDER BY 1,2;
ROLLBACK;
\echo 'Read-only report finished. Counts cannot verify vector provenance, editorial accuracy or readiness to release.'
