```sh
% gcloud

# display current config
gcloud config list

# display configs list
gcloud config configurations list

# display config
gcloud config configurations describe <name>

# switch config
gcloud config configurations activate <name>

# create config [ex:gcloud config configurations create staging]
gcloud config configurations create <name>

# set config [ex:gcloud config set compute/zone asia-northeast1-a]
gcloud config set <section>/<property> <value>

# auth : login gcloud CLI
gcloud auth login

# auth : login ADC(Application Default Credentials) for SDK / terraform
gcloud auth application-default login

# auth : set ADC quota project
gcloud auth application-default set-quota-project <project_id>

# iam : display role permissions
gcloud iam roles describe <role> --format='yaml(name,includedPermissions)'

# iam : display multiple roles permissions [ex:roles/viewer roles/storage.admin]
for role in <roles>; do gcloud iam roles describe "$role" --format='yaml(name,includedPermissions)'; done
```

$ name: gcloud config configurations list \
  | awk '{print $1}' \
  --- --headers 1
;$
$ project_id: gcloud projects list --format='value(projectId)'
$ role: gcloud iam roles list --format='value(name)'
