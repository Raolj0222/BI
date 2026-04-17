import pandas as pd
from sqlalchemy import create_engine

engine = create_engine(
    "mysql+pymysql://root:mili@2024@45.195.221.91:9030/test_db"
)

df = pd.read_sql("SELECT * FROM your_table LIMIT 100", engine)
print(df.head())
