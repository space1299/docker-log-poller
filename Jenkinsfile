pipeline {
    agent { label 'gj-test01' }

    parameters {
        choice(
            name: 'MODE',
            choices: ['restart', 'rebuild', 'rebuild-nocache'],
            description: '배포 모드 선택'
        )
    }

    environment {
        PROJECT_NAME = "LogScraper"
        DEPLOY_DIR   = "/home/testuser/${PROJECT_NAME}"
    }

    stages {
        stage('Checkout') {
            steps {
                checkout scm
            }
        }

        stage('Sync deploy files') {
            steps {
                sh '''
                    mkdir -p "$DEPLOY_DIR"

                    # docker-compose와 deploy.sh를 서버 홈 디렉토리로 복사
                    cp docker-compose.yml "$DEPLOY_DIR"/
                    cp deploy.sh "$DEPLOY_DIR"/

                    chmod +x "$DEPLOY_DIR/deploy.sh"
                '''
            }
        }

        stage('Deploy') {
            steps {
                sh '''
                    cd "$DEPLOY_DIR"
                    ./deploy.sh "${MODE}"
                '''
            }
        }
    }
}
