// CI pipeline for this fork, run by the Jenkins instance from the cloud-pipeline lab.
// Jenkins polls this repository every 2 minutes and builds new commits on main.
//
//   Source             commit summary
//   SonarQube scan     analyse the code with the in-cluster SonarQube
//   Issue gate         count unresolved BLOCKER / CRITICAL / MAJOR issues
//   Hadoop line count  runs only when the gate found none: counts the lines of every file
//                      with MapReduce on the Hadoop cluster (a second GKE cluster)
//
// The issues already present in the original code were accepted as a baseline when
// SonarQube was set up, so the gate only reacts to issues introduced afterwards.

// GET a SonarQube Web API path with the CI token. SONAR_HOST_URL is set globally by the
// Jenkins configuration; SONAR_TOKEN comes from the Kubernetes Secret sonarqube-token (see
// the pod below) and stays a shell variable, so it is never interpolated into the script.
def sonarApi(String path) {
    withEnv(["SONAR_API_PATH=${path}"]) {
        return sh(
            script: 'curl -fsS -H "Authorization: Bearer $SONAR_TOKEN" "$SONAR_HOST_URL$SONAR_API_PATH"',
            returnStdout: true,
        )
    }
}

pipeline {
    agent {
        kubernetes {
            // jnlp: the default agent container (git, curl); runs the checkout and API calls.
            // sonar-scanner: pinned for reproducible builds, same version as the baseline
            // job in cloud-pipeline (the language analyzers come from the SonarQube server).
            yaml '''
                apiVersion: v1
                kind: Pod
                metadata:
                  labels:
                    app: mayavi-ci
                spec:
                  containers:
                    - name: jnlp
                      env:
                        - name: SONAR_TOKEN
                          valueFrom: { secretKeyRef: { name: sonarqube-token, key: token } }
                    - name: sonar-scanner
                      image: sonarsource/sonar-scanner-cli:12.5.0.4351_8.5.0
                      command: [cat]
                      tty: true
                      env:
                        - name: SONAR_TOKEN
                          valueFrom: { secretKeyRef: { name: sonarqube-token, key: token } }
                        # Keep the downloaded analyzers out of the workspace that gets scanned
                        - { name: SONAR_USER_HOME, value: /tmp/.sonar }
                        - { name: SONAR_SCANNER_JAVA_OPTS, value: "-Xmx1g" }
                      resources:
                        requests: { cpu: 500m, memory: 1536Mi }
                        limits: { memory: 2Gi }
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

        stage('SonarQube scan') {
            steps {
                container('sonar-scanner') {
                    // Project key and analysis parameters: sonar-project.properties
                    sh 'sonar-scanner'
                }
                script {
                    def report = readProperties file: '.scannerwork/report-task.txt'
                    env.SONAR_PROJECT = report.projectKey
                    env.SONAR_DASHBOARD = report.dashboardUrl

                    // The scanner only uploads a report. SonarQube processes it in the
                    // background, and the issues are searchable only after that.
                    timeout(time: 10, unit: 'MINUTES') {
                        waitUntil(initialRecurrencePeriod: 5000, quiet: true) {
                            def task = readJSON(text: sonarApi("/api/ce/task?id=${report.ceTaskId}"), returnPojo: true).task
                            if (['FAILED', 'CANCELED'].contains(task.status)) {
                                error "SonarQube could not process the analysis: ${task.status} ${task.errorMessage ?: ''}"
                            }
                            return task.status == 'SUCCESS'
                        }
                    }
                    echo "Analysis processed: ${env.SONAR_DASHBOARD}"
                }
            }
        }

        stage('Issue gate') {
            steps {
                script {
                    def result = readJSON(
                        text: sonarApi("/api/issues/search?componentKeys=${env.SONAR_PROJECT}" +
                                       '&resolved=false&severities=BLOCKER,CRITICAL,MAJOR&s=SEVERITY&asc=false&ps=20'),
                        returnPojo: true,
                    )
                    env.BLOCKING_ISSUES = "${result.total}"

                    if (result.total == 0) {
                        echo 'Gate passed: no unresolved BLOCKER / CRITICAL / MAJOR issues.'
                        // Hand the files that passed the gate to the Hadoop stage, which runs in
                        // another pod: a fresh checkout there could pick up a newer, unscanned commit.
                        sh 'git archive --format=tar -o repo.tar HEAD'
                        stash name: 'source', includes: 'repo.tar'
                    } else {
                        echo "Gate failed: ${result.total} unresolved BLOCKER / CRITICAL / MAJOR issues" +
                             (result.total > result.issues.size() ? " (first ${result.issues.size()} shown)" : '') + ':'
                        for (issue in result.issues) {
                            def file = issue.component.substring(issue.component.indexOf(':') + 1)
                            echo "  ${issue.severity} ${file}:${issue.line ?: '-'}  ${issue.message}  [${issue.rule}]"
                        }
                        unstable "${result.total} blocking issues, skipping the Hadoop job. Details: ${env.SONAR_DASHBOARD}"
                    }
                }
            }
        }

        stage('Hadoop line count') {
            when {
                environment name: 'BLOCKING_ISSUES', value: '0'
                beforeAgent true
            }
            // A separate pod that runs as hadoop-submitter: Workload Identity maps this Kubernetes
            // service account to a Google service account, and RBAC on the Hadoop cluster lets
            // that account exec into the Hadoop master and nothing else. The pod that scans the
            // code never holds this identity.
            agent {
                kubernetes {
                    yaml '''
                        apiVersion: v1
                        kind: Pod
                        metadata:
                          labels:
                            app: mayavi-ci-hadoop
                        spec:
                          serviceAccountName: hadoop-submitter
                          containers:
                            # The full image (not -slim/-stable): it ships kubectl and
                            # gke-gcloud-auth-plugin. About 900 MB, pulled once per node.
                            - name: gcloud
                              image: google/cloud-sdk:595.0.0
                              command: [cat]
                              tty: true
                    '''
                }
            }
            options { skipDefaultCheckout() }
            steps {
                unstash 'source'
                container('gcloud') {
                    // HADOOP_CLUSTER and HADOOP_CLUSTER_LOCATION are set globally by the Jenkins
                    // configuration; gcloud takes the project and credentials from the GKE metadata server.
                    // run.sh (deployed with the Hadoop cluster) uploads the files to HDFS, runs the
                    // MapReduce job and prints one "file": count line per file.
                    sh '''
                        gcloud container clusters get-credentials "$HADOOP_CLUSTER" --location "$HADOOP_CLUSTER_LOCATION" --quiet
                        kubectl -n hadoop exec -i hadoop-master-0 -c namenode -- /opt/linecount/run.sh < repo.tar > linecount.txt
                    '''
                }
                sh '''
                    cat linecount.txt
                    echo "Counted $(wc -l < linecount.txt) files; the result is archived with this build as linecount.txt."
                '''
                archiveArtifacts artifacts: 'linecount.txt', fingerprint: true
            }
        }
    }
}
