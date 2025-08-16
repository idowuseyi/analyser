- docker-compose up
- docker exec -it compliance_api python manage.py makemigrations
- docker exec -it compliance_api python manage.py migrate
- docker exec -it compliance_db psql -U postgres -d compliance_db
- docker exec -it compliance_api python manage.py shell
- docker exec -it compliance_api python manage.py shell

- docker exec -it compliance_api sh

- docker exec -it compliance_api python manage.py load_regulations /app/regulations/2024_BH_SM.pdf
- docker exec -it compliance_api python manage.py load_regulations /app/regulations/2024_EC_SM.pdf
- docker exec -it compliance_api python manage.py load_regulations /app/regulations/2024_BH_SM_slim.pdf

- from analyzer.utils import store_regulations
- store_regulations()
