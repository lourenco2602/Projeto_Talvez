import os

import mysql.connector


def connectMySQL():
    # Os dados de ligação vêm sempre de variáveis de ambiente (ver ComposeListaAlunos.yaml).
    return mysql.connector.connect(
        host=os.environ["MYSQL_HOST"],
        port=int(os.environ["MYSQL_PORT"]),
        database=os.environ["MYSQL_DATABASE"],
        user=os.environ["MYSQL_USER"],
        password=os.environ["MYSQL_PASSWORD"],
        charset="utf8mb4",
        collation="utf8mb4_unicode_ci",
        connection_timeout=10
    )
