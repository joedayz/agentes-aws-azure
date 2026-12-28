using 'main.bicep'

// principalId comes from the command line: az ad signed-in-user show --query id -o tsv
param principalId = readEnvironmentVariable('PRINCIPAL_ID', '')
param modelCapacity = 50
