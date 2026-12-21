# ASK.md

Fill this in before you write any B2 code.

List up to five questions you would ask the product owner about B2 (the access check and the
cost-tagging check). Next to each one, write the assumption you'll build on until you get an
answer.

| # | Question | Assumption I'll make |
|---|---|---|
| 1 | Are there any exceptional access scenarios, such as delegated access, temporary access, or platform administrator overrides, that allow a PropertyManager to view screening reports belonging to another LandlordAccount? | No exceptions are supported by the current domain model. Access is granted only when the PropertyManager's landlord_account_id matches the LandlordAccount resolved through ScreeningReport -> Tenant -> Property. Cross-account access is denied. |
| 2 | If a tenant moves to another property or LandlordAccount, should historical screening reports remain accessible to the original account or follow the tenant's current ownership hierarchy? | Authorization follows the current Tenant -> Property -> LandlordAccount relationship because the existing models do not contain historical ownership information. Historical access is not inferred or granted. |
| 3 | How should authorization behave when ownership records are inconsistent, duplicated, or contain conflicting relationships? | Fail closed whenever the ownership chain cannot be resolved uniquely and reliably. Missing tenant or property records, ambiguous identifiers, and conflicting ownership relationships result in access being denied. |
| 4 | How should shared infrastructure that serves multiple LandlordAccounts, such as MLS synchronization, shared media storage, or centralized workers, be attributed for billing? | No shared-resource exemption or synthetic billing account will be introduced without product approval. Every taggable resource being created, updated, or replaced must have a non-blank landlord_account_id in its effective tags. Shared resources without this tag fail validation. |
| 5 | Should the cost-tagging check validate landlord_account_id against an authoritative account registry, and how should whitespace-only or unknown account values be handled? | The current check validates the presence of a non-blank string value, treating whitespace-only values as invalid. Effective tags are taken from tags_all when present, otherwise from tags. Account existence and ownership validation are outside the current scope because no authoritative account registry is provided to the checker. |
