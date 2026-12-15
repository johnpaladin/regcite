// regcite 的 Azure 資源：Container Apps 環境、Container App、一個角色指派。
// Foundry 資源（模型）已經存在，這裡只引用，不會建立或修改它。
// 部署指令見 infra/README.md。
targetScope = 'resourceGroup'

@description('image 標籤：要部署的完整 commit SHA')
@minLength(40)
@maxLength(40)
param imageTag string

@description('允許連線的 IPv4 網段，用逗號分隔，例如 203.0.113.5/32。要對所有人開放必須明確填 any')
@minLength(3)
param allowedCidrs string

@description('既有的 Foundry 資源名稱')
param foundryName string = 'aml-assistant-23303'

param location string = resourceGroup().location
param image string = 'ghcr.io/johnpaladin/regcite'

// 沒有預設值、也不接受空白：避免漏填就變成公開。/ask 沒有登入，公開後任何人都能花模型費用
var ipRules = allowedCidrs == 'any' ? [] : map(split(allowedCidrs, ','), (cidr, i) => {
  name: 'allow-${i}'
  action: 'Allow'
  ipAddressRange: trim(cidr)
})

resource foundry 'Microsoft.CognitiveServices/accounts@2026-09-01' existing = {
  name: foundryName
}

// 沒有設定 log 儲存：只能看即時 log，省掉 Log Analytics
resource env 'Microsoft.App/managedEnvironments@2026-01-01' = {
  name: 'cae-regcite'
  location: location
  properties: {
    workloadProfiles: [
      {
        name: 'Consumption'
        workloadProfileType: 'Consumption'
      }
    ]
  }
}

resource app 'Microsoft.App/containerApps@2026-01-01' = {
  name: 'ca-regcite'
  location: location
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    managedEnvironmentId: env.id
    workloadProfileName: 'Consumption'
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        external: true
        targetPort: 8080
        allowInsecure: false
        ipSecurityRestrictions: ipRules
      }
    }
    template: {
      containers: [
        {
          name: 'api'
          image: '${image}:${imageTag}'
          resources: {
            cpu: json('0.25')
            memory: '0.5Gi'
          }
          env: [
            {
              name: 'AZURE_OPENAI_ENDPOINT'
              value: 'https://${foundryName}.cognitiveservices.azure.com'
            }
            {
              // 線上版用中文原文，跟 README 的成績一致（docs/decisions/0012）
              name: 'CHUNKS_FILE'
              value: 'data/chunks_zh.jsonl'
            }
          ]
          probes: [
            {
              type: 'Startup'
              httpGet: {
                path: '/health'
                port: 8080
              }
              periodSeconds: 3
              failureThreshold: 40
            }
            {
              type: 'Readiness'
              httpGet: {
                path: '/health'
                port: 8080
              }
              periodSeconds: 10
            }
          ]
        }
      ]
      scale: {
        minReplicas: 0 // 沒人用就縮到 0，不計運算費；第一個請求要等冷啟動
        maxReplicas: 1 // 流量暴增時不會擴充，限制花費（docs/decisions/0009）
      }
    }
  }
}

// Cognitive Services OpenAI User：只能呼叫模型，範圍只有這一個 Foundry 資源
var openAiUserRoleId = '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd'

resource callModels 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(foundry.id, app.id, openAiUserRoleId)
  scope: foundry
  properties: {
    principalId: app.identity.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', openAiUserRoleId)
  }
}

output url string = 'https://${app.properties.configuration.ingress.fqdn}'
