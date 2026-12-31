# CI/CD and containerised deployment of a task management app

Flask app with Pytest, Docker, Compose, Nginx, GitHub Actions, Kubernetes (Minikube),
Terraform (local Docker), Prometheus and Grafana.

Run all commands from the project folder, in Ubuntu or WSL2.

## 1. Run and test
    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements-dev.txt
    pytest -v
    flask --app app/app.py run        # http://localhost:5000

## 2. Git and CI
    git init -b main && git add . && git commit -m "Initial task app"
Create an empty GitHub repo, then `git remote add origin <url>` and `git push -u origin main`.
The Actions tab shows tests, image build and smoke test. It does not deploy.

## 3. Docker Compose
    bash scripts/deploy.sh
App: http://localhost:8080  Prometheus: http://localhost:9090
Grafana: http://localhost:3000 (first login admin/admin), dashboard "Task app".
Logs: `docker compose logs -f app`. Stop: `docker compose down`.

## 4. Kubernetes
    minikube start
    docker build -t devops-tasks:1.0 .
    minikube image load devops-tasks:1.0
    kubectl apply -f kubernetes/
    kubectl get pods
    minikube service task-app --url

## 5. Terraform
    cd terraform
    terraform init && terraform plan && terraform apply   # http://localhost:8082
    terraform destroy

## 6. Troubleshooting practice
Run `docker compose stop app`, open the site (expect a gateway error), then check
`docker compose logs nginx`, `docker compose ps -a` and the "App up" panel.
Fix with `docker compose start app`. Write down what you saw.

## How to explain the flow
Push to GitHub -> Actions runs tests -> builds image -> starts it and checks /health.
Locally: Nginx forwards requests to Gunicorn/Flask; Prometheus reads /metrics; Grafana charts it.

## Limits
Local learning project: no cloud, no authentication or CSRF protection, SQLite storage.
