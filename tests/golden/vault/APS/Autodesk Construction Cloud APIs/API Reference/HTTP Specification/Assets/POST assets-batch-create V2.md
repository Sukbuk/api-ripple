---
aps_api: acc
source_id: golden_acc
api_title: Autodesk Construction Cloud APIs
doc_version: v1
page_kind: http_reference
display_name: POST assets:batch-create V2
portal_url: https://aps.autodesk.com/en/docs/acc/v1/reference/http/assets/assets-assets-batch-create-POST-v2/
http_method: POST
endpoint_path: https://developer.api.autodesk.com/construction/assets/v2/projects/{projectId}/assets:batch-create
scopes:
- data:write
- data:create
tags:
- aps/acc
- aps/golden_acc
- aps/reference/http
- http/post
---

<!-- apiripple:begin v=2 sha=99b7372085e5 -->
# POST assets:batch-create V2

[View on APS Portal](https://aps.autodesk.com/en/docs/acc/v1/reference/http/assets/assets-assets-batch-create-POST-v2/)

**Breadcrumb:** API Reference > HTTP Specification > Assets > POST assets:batch-create V2

## POST assets:batch-create V2

Creates a set of new assets.
**Resource:** `https://developer.api.autodesk.com/construction/assets/v2/projects/{projectId}/assets:batch-create`
**Authentication:** user context required
**Data format:** JSON
**Scopes:** data:write, data:create

### Headers
| Name | Type | Required | Description |
|------|------|----------|-------------|
| `Authorization` | string | yes | Must be Bearer `token` , where `token` is obtained via a three-legged OAuth flow. |
| `Content-Type` | string | yes | Must be application/json |

### URI Parameters
| Name | Type | Required | Description |
|------|------|----------|-------------|
| `projectId` | string | no | The Forma project ID. Must be a UUID or a project ID of the form “b.{UUID}”. |

### Body Structure
| Name | Type | Required | Description |
|------|------|----------|-------------|
| `clientAssetId` | string | yes | An identifying name for the asset such as “laundry 220V outlet”. The name need not be unique, and shouldn’t be confused with the asset ‘id’ field, which is created and assigned when the asset is created. This value appears as “Asset ID” in the Assets UI, and may sometimes be called “Name” in asset exports. |
| `categoryId` | string | yes | The ID of the category to which the asset belongs. |
| `statusId` | string: UUID | yes | The ID of the status assigned to the asset. The status must belong to the status set specified by the asset’s category. |
| `description` | string | no | A brief description of the asset. Currently limited to 1000 characters. |
| `locationId` | string: UUID | no | The ID of the location of the asset. This value is supplied through the Locations API. |
| `barcode` | string | no | A string that lists a barcode value that may be assigned to the asset. The string uses whatever format your barcode system supports. |
| `customAttributes` | object | no | An optional JSON dictionary specifying one or more custom attributes and values to be assigned to the asset. The custom attributes must belong to the set of custom attributes specified by the asset’s category. The dictionary is a set of key:value pairs that each starts with the unique custom attribute name (not to be confused with the custom attribute’s display name) followed by the attribute value. The value must use the data type defined by the attribute: For text , the value is a string. For date , the value is an ISO8601 date string with no time, for example, “2020-04-10”. For select , the value is a valid ID from the list of values defined for this custom attribute. For multi-select , the value is an array of valid IDs from the list of values defined for this custom attribute. For boolean , the value is a boolean. For numeric , the value is a string that parses as a valid floating point number (not localized). |
| `customAttributes.*` | one of | no |  |
| `customAttributes.*.0` | string | no | A String value Max length: 250 |
| `customAttributes.*.1` | array: string | no | An array of String values |
| `customAttributes.*.2` | boolean | no | A Boolean value |

### Body Structure (201)
| Name | Type | Required | Description |
|------|------|----------|-------------|
| `results` | array: object | no | Returned assets |
| `results.id` | string | no | The ID of the component. |
| `results.createdAt` | string | no | The time when the component was created (ISO8601 Date time format in UTC). |
| `results.createdBy` | string | no | The actor that created the component. This is an Autodesk / Oxygen ID. |
| `results.updatedAt` | string | no | The time when the component was last updated (ISO8601 Date time format in UTC). |
| `results.updatedBy` | string | no | The actor that last updated the component. This is an Autodesk / Oxygen ID. |
| `results.deletedAt` | string | no | The time when the component was deleted at (ISO8601 Date time format in UTC). |
| `results.deletedBy` | string | no | The actor that deleted the component. This is an Autodesk / Oxygen ID. |
| `results.isActive` | boolean | no | A flag indicating whether the component is active or inactive ( isActive is true if-and-only-if deletedAt is empty). |
| `results.version` | int | no | A global sequence number that is incremented any time a component of this type is created, updated, or deleted. If you cache components, you can use the version value to compare the cached component to the same component online to see if the component has been updated. If the online component has a higher version value, it has been updated. |
| `results.clientAssetId` | string | no | An identifying name for the asset such as “laundry 220V outlet”. The name need not be unique, and shouldn’t be confused with the asset ‘id’ field, which is created and assigned when the asset is created. This value appears as “Asset ID” in the Assets UI, and may sometimes be called “Name” in asset exports. |
| `results.categoryId` | string | no | The ID of the category to which the asset belongs. |
| `results.statusId` | string: UUID | no | The ID of the status assigned to the asset. The status must belong to the status set specified by the asset’s category. |
| `results.description` | string | no | A brief description of the asset. Currently limited to 1000 characters. |
| `results.locationId` | string: UUID | no | The ID of the location of the asset. This value is supplied through the Locations API. |
| `results.barcode` | string | no | A string that lists a barcode value that may be assigned to the asset. The string uses whatever format your barcode system supports. |
| `results.customAttributes` | object | no | An optional JSON dictionary specifying one or more custom attributes and values to be assigned to the asset. The custom attributes must belong to the set of custom attributes specified by the asset’s category. The dictionary is a set of key:value pairs that each starts with the unique custom attribute name (not to be confused with the custom attribute’s display name) followed by the attribute value. The value must use the data type defined by the attribute: For text , the value is a string. For date , the value is an ISO8601 date string with no time, for example, “2020-04-10”. For select , the value is a valid ID from the list of values defined for this custom attribute. For multi-select , the value is an array of valid IDs from the list of values defined for this custom attribute. For boolean , the value is a boolean. For numeric , the value is a string that parses as a valid floating point number (not localized). |
| `results.customAttributes.*` | one of | no |  |
| `results.customAttributes.*.0` | string | no | A String value Max length: 250 |
| `results.customAttributes.*.1` | array: string | no | An array of String values |
| `results.customAttributes.*.2` | boolean | no | A Boolean value |
| `results.companyId` | string: UUID | no | The ID of the company to which the creating user belongs in the project. |

### HTTP Status Codes
| Code | Description |
|------|-------------|
| 201 | Created |
| 400 | Bad Request |
| 401 | Unauthorized |
| 403 | Forbidden |
| 404 | Not Found |
| 409 | Conflict |
| 429 | Too Many Requests |
| 500 | Internal Server Error |

### Samples
```
curl -v 'https://developer.api.autodesk.com/construction/assets/v2/projects/:projectId/assets:batch-create' \
  -X 'POST' \
  -H 'Authorization: Bearer AuIPTf4KYLTYGVnOHQ0cuolwCW2a' \
  -H 'Content-Type: application/json' \
  -d '[
        {
          "clientAssetId": "MVS-3D2",
          "categoryId": "42",
          "statusId": "84eb6a10-dde3-475f-aaf4-b5df3aebbd0b",
          "description": "AC unit for basement",
          "locationId": "826e102a-36de-41e7-8c58-1b1696ccbba8",
          "barcode": "F0086728",
          "customAttributes": {
            "ca1": true,
            "ca2": 6.5,
            "ca4": "688f8cfb-0eb4-4289-9d18-96007875dec3",
            "ca5": [
              "9e653094-8d9e-4050-a97a-24d9c5a3786f",
              "e88357bc-e3dd-4cd8-a9e2-6d659b301e7f"
            ],
            "ca6": "text value"
          }
        }
      ]'
```
```
{
  "results": [
    {
      "id": "b302d910-b5e3-46ba-81d8-6b6d30406e14",
      "createdAt": "2020-05-01T06:00:00.000Z",
      "createdBy": "LA7ZL85MU7ML",
      "updatedAt": "2020-05-01T06:00:00.000Z",
      "updatedBy": "LA7ZL85MU7ML",
      "deletedAt": "2020-05-01T06:00:00.000Z",
      "deletedBy": "LA7ZL85MU7ML",
      "isActive": true,
      "version": 1,
      "clientAssetId": "MVS-3D2",
      "categoryId": "42",
      "statusId": "84eb6a10-dde3-475f-aaf4-b5df3aebbd0b",
      "description": "AC unit for basement",
      "locationId": "826e102a-36de-41e7-8c58-1b1696ccbba8",
      "barcode": "F0086728",
      "customAttributes": {
        "ca1": true,
        "ca2": 6.5,
        "ca4": "688f8cfb-0eb4-4289-9d18-96007875dec3",
        "ca5": [
          "9e653094-8d9e-4050-a97a-24d9c5a3786f",
          "e88357bc-e3dd-4cd8-a9e2-6d659b301e7f"
        ],
        "ca6": "text value"
      },
      "companyId": "07b5f07d-c54a-4236-a086-f84192fabdb3"
    }
  ]
}
```
<!-- apiripple:end -->
