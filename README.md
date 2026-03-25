# trase_mri

Have persons who participate in multiple studies. Each study may have a variety  of imaging, clinical and cognition measures.  


Objectives

1. Organize the data in a database so that it can be easily queried to identify persons who have a specific combination of scans, scan quality,  age, sex, symptom severity, etc.
2. We need to create a normalized schema of the data in the xlsx file workbooks that can be used to store the data.
3. For demo purposes, we will use a local sqlite database.
4. We want to store the data so that it can be easily accessed programmatically (no manual error prone operations in Excel! )
5. Future proof data organization so that it can be understood by agents by exposing the data through a REST API using FastAPI.
6. Using the REST API, we will use claude code to ask questions such as list all the subjects, list all the data we have for a subject. 


