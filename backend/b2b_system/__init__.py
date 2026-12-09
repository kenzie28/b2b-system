import pymysql

# Django's mysql backend expects mysqlclient. PyMySQL is pure Python, so the
# image does not need libmysqlclient.
pymysql.install_as_MySQLdb()

from .celery import app as celery_app

__all__ = ('celery_app',)
