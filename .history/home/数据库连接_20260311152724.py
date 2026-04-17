import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.engine import URL

engine = create_engine(
    URL.create(
        "mysql+pymysql",
        username="root",
        password="mili@2024",
        host="45.195.221.91",
        port=9030,
        database="dev_mania_R2026012616291138703320",
    )
)

df = pd.read_sql("SELECT * FROM your_table LIMIT 100", engine)
print(df.head())
