# Copy only pgvector 1.0.0 from its published PG16 Trixie build. Both
# stages use the same PostgreSQL package, user, data path and architecture.
FROM pgvector/pgvector:pg16@sha256:e6d8e5e37ceb25639628e11ca011b90ff6f2b7beb9c2698b2575f3b0038a4c30 AS vector
FROM postgres:16-trixie@sha256:ecbbbb0453093dc78b6b392958709fe7a7c631c1e860f0123ef4938c2c5246ea

RUN --network=none --mount=type=bind,from=vector,target=/donor \
    set -eu; \
    test "$PG_MAJOR" = 16; \
    test "$PGDATA" = /var/lib/postgresql/data; \
    test "$(id -u postgres):$(id -g postgres)" = 999:999; \
    test "$(dpkg-query -W -f='${Version}' postgresql-16)" = "$(dpkg-query --admindir=/donor/var/lib/dpkg -W -f='${Version}' postgresql-16)"; \
    for pkg in libc6 libc-bin libc-l10n locales; do \
        dpkg --compare-versions "$(dpkg-query -W -f='${Version}' "$pkg")" ge '2.41-12+deb13u6'; \
    done; \
    for pkg in login.defs passwd; do \
        dpkg --compare-versions "$(dpkg-query -W -f='${Version}' "$pkg")" ge '1:4.17.5-0+deb13u1'; \
    done; \
    lib=/usr/lib/postgresql/16/lib; ext=/usr/share/postgresql/16/extension; \
    grep -Fxq "default_version = '1.0.0'" /donor$ext/vector.control; \
    cp -a /donor$lib/vector.so "$lib/"; \
    cp -a /donor$lib/bitcode/vector /donor$lib/bitcode/vector.index.bc "$lib/bitcode/"; \
    cp -a /donor$ext/vector.control /donor$ext/vector--*.sql "$ext/"; \
    cp -a /donor/usr/share/doc/pgvector /usr/share/doc/
