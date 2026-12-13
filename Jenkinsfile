// CI pipeline for this fork, run by the Jenkins instance from the cloud-pipeline lab.
// Jenkins polls this repository every 2 minutes and builds new commits on main.
//
// Stage 5: verify the GitHub connection (checkout + commit summary).
// Stage 6 will add the SonarQube scan and the Hadoop line-count gate.
pipeline {
    agent {
        kubernetes {
            // Only the default jnlp container (it ships with git), so the
            // workspace and all commands run as the same non-root user.
            yaml '''
                apiVersion: v1
                kind: Pod
                metadata:
                  labels:
                    app: mayavi-ci
            '''
        }
    }

    options {
        disableConcurrentBuilds()
        timeout(time: 30, unit: 'MINUTES')
        buildDiscarder(logRotator(numToKeepStr: '20'))
    }

    stages {
        stage('Source') {
            steps {
                sh '''
                    echo "repository: $GIT_URL"
                    echo "branch:     $GIT_BRANCH"
                    echo "commit:     $GIT_COMMIT"
                    git log -1 --format='author:     %an%ndate:       %ci%nsubject:    %s'
                    echo "files:      $(git ls-files | wc -l)"
                '''
            }
        }
    }
}
