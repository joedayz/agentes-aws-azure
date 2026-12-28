using 'main.bicep'

param principalId = readEnvironmentVariable('PRINCIPAL_ID', '')
param searchSku = readEnvironmentVariable('SEARCH_SKU', 'free')
param searchLocation = readEnvironmentVariable('SEARCH_LOCATION', 'centralus')
