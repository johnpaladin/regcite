// regcite 的 Azure 資源：Container Apps 環境、Container App、登入設定與登入用的識別、一個角色指派。
// Entra 的 app registration 在入口網站手動建立，這裡只用它的 client ID。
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

@description('Entra app registration「regcite」的 Application (client) ID')
@minLength(36)
@maxLength(36)
param authClientId string

param location string = resourceGroup().location
param image string = 'ghcr.io/johnpaladin/regcite'

// 沒有預設值、也不接受空白：避免漏填就變成公開。登入由下面的 auth 負責，這裡是第二層，也是緊急開關。
// 第一次部署一定要先全擋：app 比 auth 早建好，中間那段時間沒有登入保護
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

// 只用來證明「這是 regcite」以完成登入，取代 client secret；沒有任何 Azure 權限。
// Entra 只接受使用者指派的識別當憑證，所以不能沿用 app 的系統指派識別
resource loginIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2024-11-30' = {
  name: 'id-regcite-login'
  location: location
}

resource app 'Microsoft.App/containerApps@2026-01-01' = {
  name: 'ca-regcite'
  location: location
  identity: {
    type: 'SystemAssigned, UserAssigned' // 系統指派：呼叫模型；使用者指派：登入
    userAssignedIdentities: {
      '${loginIdentity.id}': {}
    }
  }
  properties: {
    managedEnvironmentId: env.id
    workloadProfileName: 'Consumption'
    configuration: {
      activeRevisionsMode: 'Single'
      secrets: [
        {
          // 名稱是 Easy Auth 規定的：看到它就改用識別登入。值是識別的 client ID，不是密碼
          name: 'override-use-mi-fic-assertion-client-id'
          value: loginIdentity.properties.clientId
        }
      ]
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
              // 線上版用中文原文（docs/decisions/0012），加上一份虛構的法遵文件，示範角色過濾
              name: 'CHUNKS_FILE'
              value: 'data/chunks_zh.jsonl,data/chunks_internal_zh.jsonl'
            }
            {
              // 角色從登入資訊讀取。只有下面的 auth 開著時才能設成 true，否則登入資訊可以偽造
              name: 'EASY_AUTH'
              value: 'true'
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

// Easy Auth：沒登入的請求導向 Entra 登入頁，不會進到程式（docs/decisions/0013）
resource auth 'Microsoft.App/containerApps/authConfigs@2026-01-01' = {
  parent: app
  name: 'current'
  properties: {
    platform: {
      enabled: true
    }
    globalValidation: {
      unauthenticatedClientAction: 'RedirectToLoginPage'
      redirectToProvider: 'azureactivedirectory'
    }
    identityProviders: {
      azureActiveDirectory: {
        enabled: true
        registration: {
          clientId: authClientId
          clientSecretSettingName: 'override-use-mi-fic-assertion-client-id'
          openIdIssuer: '${environment().authentication.loginEndpoint}${tenant().tenantId}/v2.0' // 只接受自己的租用戶
        }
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

// 在 app registration 加 federated credential 時，用來核對選到的識別
output loginIdentityPrincipalId string = loginIdentity.properties.principalId
output url string = 'https://${app.properties.configuration.ingress.fqdn}'
