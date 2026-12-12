<div align="center">

<img src="frontend/src/assets/branding/deepproof-logo.png" alt="DeepProof Logo" width="320"/>

# DeepProof

### Privacy-Preserving Trusted-Circle Request Verification

**Verify the request, not just the message.**

Developed by **Team ByteBunch** for **UniHack 2026**

![React](https://img.shields.io/badge/React-TypeScript-61DAFB?logo=react&logoColor=white)
![Python](https://img.shields.io/badge/Python-FastAPI-009688?logo=python&logoColor=white)
![Midnight](https://img.shields.io/badge/Midnight-Zero_Knowledge-111827)
![Cardano](https://img.shields.io/badge/Cardano-Preprod-0033AD?logo=cardano)
![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)
![Status](https://img.shields.io/badge/Status-Integrated_Prototype-success)

</div>

---

## Repository and Submission Notice

This repository contains the source code, technical documentation,
integration components and validation tests for DeepProof.

The `main` branch is designated as the official assessment and final
submission branch following approval and merging of the final system
integration pull request.

The `integration/final-system` branch contains the validated integrated
application prepared for final submission.

Earlier development branches and pull requests are intentionally
preserved to maintain transparency, development history and individual
team contribution evidence.

For assessment and application execution, use the final integrated
system rather than combining implementations from historical branches.

---

## Table of Contents

- [Project Overview](#project-overview)
  - [Problem Statement](#12-problem-statement)
  - [Proposed Solution](#13-proposed-solution)
  - [Aim and Objectives](#14-project-aim-and-objectives)
  - [Target Users](#15-target-users)
  - [Scope](#16-scope)
  - [Viability and sustainability](#17-viability-and-sustainability)
  - [Innovation and Technical contribution](#18-innovation-and-technical-contribution)
- [Key Features](#key-features)
- [System Architecture](#system-architecture)
- [Backend and API Architecture](#backend-and-api-architecture)
- [Database Architecture](#database-architecture)
- [Verification Workflow](#verification-workflow)
- [Verification Outcomes](#verification-outcomes)
- [Midnight Integration](#midnight-integration)
- [Cardano Integration](#cardano-integration)
- [Security and Privacy](#security-and-privacy)
- [Technology Stack](#technology-stack)
- [Repository Structure](#repository-structure)
- [System Integration and Deployment](#system-integration-and-deployment)
- [Getting Started](#getting-started)
- [Testing and Validation](#testing-and-validation)
- [Security Audit and Limitations](#security-audit-and-limitations)
- [Demo Video](#demo-video)
- [Documentation](#documentation)
- [Repository Branches](#repository-branches)
- [Team and Contributions](#team-and-contributions)
- [References supplied with the technical contribution](#references-supplied-with-the-technical-contribution)
- [License](#license)

---

## Project Overview

### 1.1 Project Background

Online messaging has become a common method of communication, allowing sensitive information to be exchanged easily. However, people often trust messages that appear to come from someone they know, creating opportunities for impersonation and deception. With the development of generative artificial intelligence, misleading messages can now be made more convincing, increasing the risks associated with social engineering and financial fraud (Federal Bureau of Investigation [FBI], 2024).

The impact of such activities can be seen in the financial losses reported by consumers. In 2024, losses from text message scams reported to the United States Federal Trade Commission (FTC) reached US$470 million, more than five times the amount reported in 2020 (Federal Trade Commission, 2025).

To reduce similar risks associated with business email compromise, the FBI (n.d.) recommends verifying sensitive requests independently. Therefore, rather than relying solely on the original message, individuals need a separate means of confirming whether the requested action has been authorised by its claimed sender.

### 1.2 Problem Statement

When receiving a sensitive request, individuals may find it difficult to determine whether the requested action has genuinely been authorised. Although the message may appear to come from a familiar person, neither the apparent sender identity nor the message content is sufficient to establish authorisation.

To address this problem, three main aspects need to be considered:

- Authorisation: Establishing whether the expected sender confirms or rejects the recorded request.
- Integrity: Ensuring that the verification evidence corresponds to the request being examined.
- Accountability: Preserving verification evidence for later examination.

In situations where the expected sender may not be available to respond directly; trusted individuals could therefore provide supporting information regarding the request. However, such information cannot be treated as direct authorisation from the expected sender.

### 1.3 Proposed Solution

To address this problem, DeepProof provides a separate platform through which users can record suspicious written requests and seek confirmation within a trusted circle. Each participant accesses the system through an authenticated account, while circle membership and device approval establish the required trust conditions.

Once a request is created, the expected sender can review its details and submit a digitally signed confirmation or rejection. If a direct response is unavailable, other eligible members can provide supporting evidence or raise concerns. Based on the accepted responses, the system determines the verification outcome according to the policy associated with the request.

Rather than attempting to detect whether the original message is fake or manipulated, DeepProof examines evidence associated with the recorded request. The application also preserves this evidence for later verification. However, determining original message authorship, detecting AI-generated media and executing financial transactions remain outside its scope.

### 1.4 Project Aim and Objectives

#### 1.4.1 Project Aim

To develop a privacy-conscious request verification platform that helps individuals make informed decisions regarding sensitive written requests through authenticated responses and verifiable evidence.

#### 1.4.2 Project Objectives

- Establish trust through authenticated accounts, approved circle memberships and trusted devices.
- Enable digitally signed sender decisions and corroboration from eligible circle members.
- Associate verification evidence with the relevant request and enforce the applicable verification policies.
- Protect private credential information using Midnight zero-knowledge proofs.
- Enable independent verification of receipt integrity through commitments registered on Cardano.
- Present verification outcomes and historical evidence clearly to users.

### 1.5 Target Users

Families and trusted personal networks are the primary target users of DeepProof, as individuals within these groups may receive sensitive requests from people they know. By providing a separate verification platform, the application allows users to seek confirmation before acting on such requests.

While the current prototype focuses on personal networks, its use could be extended to small businesses and organisational teams where sensitive instructions require additional verification.

**Table 1 - Target Users and Value Proposition**

| Target users | Example application | Expected benefit |
| --- | --- | --- |
| Families | Unexpected requests for financial assistance | Additional assurance before transferring funds |
| Trusted personal networks | Requests for confidential information | Confirmation from known contacts |
| Small businesses | Payment instructions and account changes | Additional verification controls |
| Organisation teams | Sensitive document or access requests | Improved accountability |

As DeepProof operates separately from existing messaging platforms, users can continue using their usual communication services without having to replace them.

### 1.6 Scope

**Table 2**

| Within scope | Outside scope |
| --- | --- |
| Account, trusted-circle and device management | General-purpose messaging services |
| Verification of recorded written requests | AI-generated text and multimedia deepfake detection |
| Signed sender decisions and eligible corroboration | Universal identity certification and hardware-backed device possession verification |
| Policy evaluation and request lifecycle management | Financial transaction execution and risk assessment |
| Off-chain Midnight credential proof operations | On-chain execution of Midnight smart contracts |
| Receipt generation and Cardano commitment verification | Publication of private witnesses or complete verification records on-chain |
| Historical evidence preservation and examination | Independent determination of original message authorship |

### 1.7 Viability and sustainability

Initially, DeepProof could be introduced to families and trusted personal networks through small-scale pilot programmes. Feedback from these users would help identify difficulties in account setup and request verification. Based on these findings, the application could be improved before introducing it to larger organisational settings.

Although DeepProof is an open-source application, revenue could be generated through optional services such as managed hosting, maintenance and technical support. Such service-based business models are already used within the open-source software sector (Duparc et al., 2022). Small businesses and organisations requiring these services could therefore become potential paying customers.

While the integrated prototype demonstrates technical feasibility within its tested environment, its commercial viability has not yet been evaluated. Further assessment would need to consider how frequently users access the application, whether they are willing to pay for additional services and the costs associated with hosting, proof generation and blockchain registration.

### 1.8 Innovation and Technical contribution

Digital authentication establishes control over an authenticator associated with a registered identity (Temoshok et al., 2025). However, authenticating an individual does not necessarily establish whether that individual has authorised a particular action. Existing security guidance therefore recommends treating authentication and transaction authorisation as separate processes (OWASP Foundation, n.d.).

DeepProof applies this approach to sensitive requests received outside the application. In addition to direct sender confirmation, the system allows eligible circle members to provide supporting evidence. However, the two forms of evidence are evaluated separately, as corroboration does not establish explicit sender authorisation.

To support this process, DeepProof integrates Midnight and Cardano. While Midnight enables off-chain zero-knowledge proof verification without disclosing the private credential secret to the independent verifier (Midnight, n.d.), Cardano allows receipt commitments to be registered through transaction metadata for later verification (Cardano Developer Portal, n.d.).

Through the integration of these technologies, the prototype demonstrates genuine Midnight proof generation and verification, policy-controlled evidence acceptance and live receipt registration on the Cardano Preprod test network. This allows DeepProof to preserve verifiable evidence while distinguishing cryptographic validity, participant eligibility and sender authorisation.

---

## Key Features

| Feature | Description |
| --- | --- |
| Account Authentication | Account registration, login and authenticated session management. |
| Trusted Circles | Controlled membership and invitation-based onboarding. |
| Device Trust | Device registration, approval and compromise handling. |
| Secure Request Creation | Request-specific challenges and cryptographic request binding. |
| Direct Authorisation | Signed confirmation from the expected sender. |
| Direct Rejection | Signed rejection of a request by the expected sender. |
| Trusted-Circle Corroboration | Supporting or concerning evidence from eligible circle members. |
| Policy Evaluation | Backend-authoritative evaluation of verification evidence and timing conditions. |
| Midnight Proofs | Privacy-preserving corroboration proof generation and verification. |
| Cardano Commitments | Blockchain anchoring of cryptographic receipt commitments. |
| Verification Receipts | Structured evidence of final verification outcomes. |
| Independent Verification | Verification of portable receipts and their associated evidence. |
| Request History | Access to relevant active, completed and cancelled requests. |
| Account Security | Password changes, session invalidation and device management. |
| Receipt Recovery | Durable submission tracking and recovery safeguards. |

---

## System Architecture

The integrated service and deployment diagram is provided in [System Integration and Deployment](#system-integration-and-deployment).

DeepProof uses a modular architecture that separates the user
interface, application logic, cryptographic proof operations and
blockchain receipt registration.


### Architecture Components

| Component | Responsibility |
| --- | --- |
| Frontend | User interaction, authentication flows, request management and receipt presentation. |
| Backend | Authoritative application state, access control and verification orchestration. |
| Decision Verification | Signature validation, request binding and device trust evaluation. |
| Policy Engine | Eligibility, corroboration, timing and final outcome evaluation. |
| Midnight Runtime | Zero-knowledge proof generation and verification. |
| Cardano Service | Receipt commitment registration, verification and recovery. |
| Application Database | Persistent application, identity, request and evidence state. |
| Receipt Database | Durable blockchain submission and recovery state. |

---

## Backend and API Architecture

### 6.1 Backend Architecture and Module Organisation
The DeepProof backend uses a modular architecture implemented in Python using the FastAPI framework (FastAPI, n.d.), while each component is built according to functional responsibilities, separating account management, request processing, decision handling, policies and cryptographic proofs (ByteBunch, 2026). This structure supports maintainability, testing at a component level and integration via shared service contracts (ByteBunch, 2026). 

The backend exposes REST API endpoints where communication occurs between the DeepProof frontend with authoritative application services. Midnight provides privacy preserving proof generation and verification while a dedicated separate TypeScript based Cardano service manages blockchain receipt registration and commitment verification. (ByteBunch, 2026). 

**Table 6.1: Backend Module Organisation**


| Module | Responsibility |
| --- | --- |
| api/ | Application API routes, service dependencies and error handling |
| app/ | Authentication (user identity, membership), device trust, database and integration service |
| request_management/ | Verification request and challenge lifecycle management |
| decisions/ | Signing decisions, finalization and receipt processing, outcome determination |
| policy/ | Policy enforcement, eligibility, Midnight proof integration |
| cardano/ | Blockchain receipt registration, commitment verification, transaction recovery |
| shared/ | Shared formats, digital signatures, canonicalisation and commitment utilities |
| tests/ | Integration tests and consolidated backend regression |
| docs/ | Technical specifications and documentation for integration |


Note: Information has been taken based on the DeepProof consolidated backend repository (ByteBunch, 2026).

### 6.2 Application Initialisation and Core Services
DeepProof uses the application factory mechanism to initialise its FastAPI backend. The ‘main.py’ module manages the integrated database initialisation, creation of core services and API route registration. The consolidated application initialises the genuine Midnight runtime and connects all the components related to policy enforcement, account onboarding, request management, corroboration and receipt services.  (ByteBunch, 2026) The entry point for deployment is ‘deployment.py’ . Prior to starting the application, the modules checks that the necessary configuration options and runtime sources are set, invalid or missing mandatory configurations prevents launch of the application, supporting fail closed behaviour.

Additionally, ‘recover_receipts.py’ offers a distinct entry point to handle pending receipt operations and recovery interrupted registration procedures.(ByteBunch, 2026) 
### 6.3 Authentication, Identity and Session Management
DeepProof enables account registration and authentication using email and password mechanisms. Upon successful authentication, the backend sends a bearer token that is opaque and associated with a persistent account session. Authenticated API requests use the token as part of the user’s identity to get their account, device and circle data. 

The backend deals with session time outs, revocations, logouts, profile updates and password. Registration does not equate to being a member of the trusted circle or device authorisation. Performing verification related operations also requires additional identity and trust checks to ensure that authentication and authorisation remains separate. (ByteBunch, 2026) 
### 6.4 Circle, Membership and Device Management
DeepProof manages trusted circles via backend services, which include mechanisms that support the creation of trusted circles, single use invitations, membership applications and administrative approval for circle membership. The tracking of membership includes records of user roles, permissions and status, enabling the backend to enforce circle access control.

Device registration and membership approval are handled separately. Newly registered devices should have the necessary level of trust approval before gaining verification access. Backend also includes mechanisms that support returning device recognition, device compromise reporting and historical membership and device trust records. These mechanisms provide assurance that having an account authentication alone does not grant authority to carry out verification operations.(ByteBunch, 2026)
### 6.5 Request and Challenge Management
The request management module handles the creation, validation, locking and lifecycle of verification requests. Once requests have been validated, they are canonicalised and hashed to ensure a consistent request identity and protect the integrity of the original information.

Each locked request has a corresponding challenge containing a cryptographic commitment, challenge in creation timestamp and an expiry timestamp. This is how verification is bound to the corresponding request.

The backend component manages request status, challenge expiry, cancellation and corroboration availability and ensures correctness of their lifecycle due to use of authoritative server side timing mechanisms. All these mechanisms prevent invalid lifecycle transitions and restrict evidence submission based on current request state and applicable policy requirements.(ByteBunch, 2026)

### 6.6 Decision Processing and Finalisation
The decision processing component involves the evaluation of accepted sender decisions and corroborative evidence against the relevant verification policies. The outcome engine identifies whether the request directly approved by the sender, rejected, corroborated but not authorised or unverified.

The finalisation workflow records the authoritative record of the outcome and coordinates the subsequent receipt processing. Direct sender authorisation remains distinct from trusted circle corroboration so that supporting evidence is not viewed as sender consent. The finalisation records ensure the verification outcome and its associated evidence for retrieval and verification.(ByteBunch, 2026)

### 6.7 Corroboration and Receipt Services
The corroboration service handles supporting evidence from trusted circle members when corroboration is allowed. It integrates Midnight proof verification with authoritative policy and the lifecycle before accepting evidence.

The main responsibilities of the corroboration service include:
- Verifying and validating proofs submitted alongside their respective request context.
- Revalidating membership, device trust and policies associated with the request lifecycle.
- Preventing duplicate corroboration by the same member.
- Atomically persisting accepted policy decisions and corroboration evidence.
- Preserving original evidence and timestamps as well as the associated proof references throughout the process of historical retries.

The receipt service operates following request finalisation and is responsible for:
- Creating receipts containing the verification outcome and associated evidence.
- Coordinating receipt commitment generation and Cardano registration.
- Managing the persistence of receipts and managing registration failures.
- Enabling receipt verification independently.
Receipt processing occurs separately from request finalisation, which means that any failures in the blockchain registration process will not affect an outcome that was already verified and documented. (ByteBunch, 2026)

### 6.8 REST API Architecture and Key Endpoints
DeepProof exposes REST API endpoints through FastAPI to enable communication between frontend and backend services using HTTP methods and JSON based request and response structures. The endpoints are logically organised based on their functional responsibilities,  including authentication, circle management, request processing, Midnight proof generation and receipt verification.

**Table 6.2: Key REST API Endpoints**

| HTTP Method | API Endpoint | Purpose |
| --- | --- | --- |
| POST | /api/auth/register | Register user account |
| POST | /api/auth/login | Authenticate a user |
| GET | /api/auth/session | Retrieve the current session |
| POST | /api/circles | Create a trusted circle |
| GET | /api/circles/{circleId} | Retrieve circle information |
| POST | /api/account/devices/register | Register a device |
| POST | /api/requests | Create a verification request |
| GET | /api/requests | Retrieve the user’s request |
| GET | /api/requests/{requestId}/status | Retrieve authoritative request status |
| GET | /api/challenge/inbox | Retrieve actionable sender challenges |
| POST | /api/challenges/{challengeId}/decision | Submit a direct sender decision |
| POST | /api/requests/{requestId}/early-corroboration | Request early corroboration |
| GET | /api/midnight/credentials/{circle_id}/status | Retrieve credential status |
| POST | /api/midnight/requests/{request_id}/proof | Generate a Midnight proof |
| POST | /api/requests/{request_id}/corroborations | Submit corroboration evidence |
| POST | /api/requests/{request_id}/cancel | Cancel an eligible request |
| GET | /api/requests/{requestId}/result | Retrieve or resolve the verification outcome |
| POST | /api/receipts/verify | Independently verify a receipt |


Note: Selected endpoints from DeepProof consolidated backend repository (ByteBunch, 2026). Consult the final backend route definitions for exact paths and parameter names.

Protected endpoints require authentication and applicable authorisation to be executed. Detailed specifications for each endpoint including model classes, request and response models, are documented in the backend repository. API availability does not mean the respective frontend functionality has already been implemented.
### 6.9 API Security, Error Handling and Integration Status
DeepProof provides API security via authenticated sessions, validated device identity checks, circle specific permissions and server side request validation. Protected operations require valid authorisations before accessing or modifying to protect application data. 

The backend provides standardised errors with specific HTTP status codes to distinguish different failure conditions.

**Table 6.3: API Error Handling**


| HTTP Status Code | Description |
| --- | --- |
| 400 | Invalid request or context binding |
| 401 | Missing or invalid authentication |
| 403 | Access denied or insufficient permissions |
| 409 | Conflict with the current system state |
| 413 | Request payload exceeds the permitted size |
| 415 | Unsupported media type |
| 422 | Invalid request data or submission structure |
| 429 | Request rate or processing capacity exceeded |
| 503 | Required service or dependency unavailable |


Note: selected error responses from the DeepProof consolidated backend.  (ByteBunch, 2026)

DeepProof follows a fail closed API behaviour which refuses any operation when mandatory validation or service dependencies are unavailable. The back end provides endpoints that support the required principal verification. However, the frontend integration handover identifies outstanding requirements including authorised corroboration retrieval, corroboration receipt history, stored receipt retrieval and other supporting workflows. These require to be reconciled during final system integration. (ByteBunch, 2026)


> Final integration update: The preceding handover observations describe an earlier integration stage. See Testing and Validation and the final integration status documentation for the validated final workflows and remaining limitations.

### 6.10 Idempotency and Submission Reconciliation

DeepProof implements durable, idempotency based mechanisms to ensure submission consistency when corroboration requests have been submitted in error and are reprocessed because of a network failure or uncertain responses. DeepProof allows an idempotency key to be optionally associated with an authenticated user, device, request and submission content.

When an identical submission request is made and the same key is provided, the backend preserves the original submission identifier and receipt timestamp. If the same key is reused to submit different content, this will result in a conflict response. Submission identities are stored in an SQLite database, allowing reconciliation across application restarts.

Idempotency does not bypass authentication, policy or evidence acceptance requirements, but allows consistent retry handling while preserving evidence integrity and preventing duplicate acceptance.(ByteBunch, 2026)

---

## Database Architecture

### 7.1 Database Design and Storage Architecture

DeepProof utilises SQLite as its relational database management system Providing persistent storage through a lightweight, file based architecture that does not require a separate database server

The storage architecture consists of an application database that is used across the platform as managed by the Python backend and a second isolated receipt database that is managed by the TypeScript based cardano service. This separation is an important architectural decision that separates core application data from blockchain registration and transaction recovery data

Both databases are set up with foreign key constraints and use a transactional mechanism to ensure data integrity. Database locations are configurable through environment variables, supporting isolated development, testing and deployment environments. (ByteBunch, 2026)

### 7.2 Application and Receipt Databases

DeepProof makes use of two separate SQLite databases to ensure smooth functioning of the application and blockchain related receipt management.

**Table 7.1: Database Responsibilities**

| Database | Stored Information |
| --- | --- |
| Application database | User accounts, sessions, devices, device trust history, circles, memberships, credentials, requests, challenges, decisions, corroboration evidence, finalisation records and receipt recovery information |
| Receipt database | Receipt content, cryptographic salts, commitments, transaction hashes, signed and unsigned transactions, registration status, submission intents and wallet recovery information |

Note: Based on the DeepProof Consolidated back-end repository.  (ByteBunch, 2026)

The application database is managed by the Python backend and the receipt database is maintained by Cardano service. Their storage locations are determined by the DEEPPROOF_DB_PATH and DEEPPROOF_RECEIPT_DB_PATH Environment variables  respectively.

Thus, both the management of blockchain registration and transaction recovery can be managed independently of core application operations, while at the same time maintaining a link between the verification results and the respective receipts.

### 7.3 Database Schema and Main Entities

The DeepProof database schema is structured to persistently store records according to their  functional responsibilities, providing support for identity management, trusted circles, request validation, policy enforcement, cryptographic evidence and blockchain receipts registration as well as other functionalities.
**Table 7.2: Main Database Entities and Responsibilities**

| Entity Group | Main Database Tables | Responsibility |
| --- | --- | --- |
| Account and identity | users, account_credentials, account_sessions | User identity, authentication and session management |
| Device management | devices, account_devices, device_trust_history, circle_device_trust | Device registration, recognition and trust management |
| Circle and membership | circles, circle_members, member_roles, member_permissions | Trusted circles, membership roles and access permissions |
| Circle onboarding | circle_invitations, membership_applications | Invitations and membership approval |
| Request management | requests, challenges, request_cancellations | Verification requests, challenge issuance and cancellation records |
| Decision and finalisation | decisions, finalisations | Sender decisions and authoritative verification outcomes |
| Corroboration | corroborations, corroboration_submission_identities, corroboration_historical_references | Supporting evidence, submission reconciliation and historical references |
| Policy management | policy_snapshots, policy_decisions, policy_refusals, policy_audit | Versioned policies, policy evaluation and audit records |
| Midnight credentials and proofs | member_credentials, midnight_witnesses, stored_proofs | Credential records, private witness storage and proof persistence |
| Receipt management and Recovery | receipt_recovery, receipts, receipt_submission_intents, receipt_wallet_resolutions, receipt_wallet_operation_owner | Receipt persistence, blockchain registration and transaction recovery |

Note: Selected database tables from the DeepProof repository.  (ByteBunch, 2026)

In addition to these functions, there are additional supporting tables in the schema that track historical trust, membership history and device session associations and schema migrations. These structures support historical evidence verification, controlled state transitions and recovery following interrupted operations.

### 7.4 Entity Relationship Diagrams

The entity relationship diagrams illustrate the key entities and relationships that comprise the DeepProof application and receipt database. They identify the primary keys, foreign keys and the relationship cardinalities, differentiating database enforced relationships from logical associations maintained through application services.

**Figure 1: Application database ERD**

![Figure 1: Application database ERD](docs/images/application-database-erd.jpeg)

Developed from the DeepProof application database schema (ByteBunch, 2026).Identity, devices, circles, requests, challenges, decisions, policy, corroboration and evidence.

**Figure 2: Receipt database ERD**

![Figure 2: Receipt database ERD](docs/images/receipt-database-erd.jpeg)

Developed from the Cardano receipt storage schema (ByteBunch, 2026).Receipts, blockchain registration, submission intents and wallet recovery.

### 7.5 Primary Keys, Foreign Keys and Constraints

DeepProof relies on relational database constraints to preserve data integrity and ensure data consistency across its application and receipt databases.
- Primary keys: Uniquely identify records such as User IDs, Device IDs, Receipt IDs
- Foreign keys: Maintain referential integrity between related entities such as devices and device owners, and receipts and their associated submission intents.
- UNIQUE constraints: Prevent duplicate values including receipt request identifiers, cryptographic commitments and transaction hashes.
- NOT NULL constraint: Mandatory presence of data before records are stored
- CHECK constraints: Limit values to permitted states such as receipt registration statuses as PENDING, CONFIRMED, FAILED, and UNAVAILABLE

In both SQLite databases foreign keys are explicitly enabled to ensure enforcement. All these constraints complement application level validation and help prevent inconsistent records, invalid references and duplicate registration of receipts. (ByteBunch, 2026).

### 7.6 Database Initialisation and Migrations

DeepProof creates and initializes an application database through foundation and integrated schema initialisation routines. It creates the necessary tables, allows foreign keys and implements a schema migration that takes place in control transactions.

Additive migrations introduce new columns and supporting structures while still ensuring that existing data is retained. Specialised migration routines are used to manage all of the DeepProof entities, historical decision evidence, corroboration history and idempotency records. The integrated initialisation process also performs foreign key Integrity checks during the initialisation process, which will automatically reject incompatible schema structures that require explicit migration.(ByteBunch, 2026).

The Cardano service independently initialises its receipt database using conditional table creation, Write-Ahead Logging (WAL) An enforcement of the use of foreign Keys, making these processes scalable for schema migrations and to preserve received and verification information. .(ByteBunch, 2026).

### 7.7 Transactions, Concurrency and Data Integrity

DeepProof uses SQLite transactions to ensure atomicity and consistency during database operations. In this case the backend uses BEGIN IMMEDIATE to secure a write transaction before altering records. Committing successful operations and rolling back changes when exceptions occur. Upon corroboration acceptance, mandatory validation is repeated within the write transaction to reduce race conditions and prevent duplicate acceptance. The persistent process for the proof is already completed before this transaction begins, reducing the duration of database write locks.

The Cardano receipt database uses a Write Ahead Logging (WAL), immediate write transactions and busy timeout of 5,000 milliseconds to manage concurrent database access. By these mechanisms, together with database constraints and application level validation, support consistent state transitions and preserve data integrity during concurrent operations

### 7.8 Historical Evidence and Recovery State Preservation

DeepProof preserves historical verification evidence to support subsequent auditing and receipt verification. All corroboration records that get accepted retain, unchanged the original signed payload along with its digital signature, the device and member identifiers, receipt and acceptance timestamps, as well as policy decision identifier associated with the transaction. In addition, historical device trust and credential records can be used to prove that device trust conditions applicable at time of evidence acceptance were met.

Recovery information is also preserved across both databases. The application database maintains request level receipt recovery states and attempt counts, while the Cardano receipt database preserves receipt content, cryptographic salts, commitments, transaction hashes, signed transactions and submission intents.

These mechanisms facilitate recovery following the service interruptions due to unforeseen issues without regenerating receipts or resubmitting blockchain transactions. Any transaction status that cannot be determined is reconciled before new submission attempts, preserving the integrity of existing evidence and registration records (ByteBunch, 2026).

---

## Verification Workflow


The principal verification and finalisation paths are described in Backend and API Architecture. The actual application additionally enforces
request expiry, cancellation restrictions, early corroboration
conditions, eligibility checks and transactional safeguards.

Cancelled requests do not produce a final verification receipt.

---

## Verification Outcomes

DeepProof distinguishes four final verification outcomes.

| Outcome | Meaning |
| --- | --- |
| **Directly Authorised** | The expected sender has provided an accepted, cryptographically verified authorisation. |
| **Rejected** | The expected sender has provided an accepted, cryptographically verified rejection. |
| **Not Directly Authorised** | The applicable corroboration policy has been satisfied, but direct authorisation has not been established. |
| **Unverified** | The available evidence does not satisfy the applicable verification requirements. |

### Important Distinction

Corroboration is not equivalent to direct authorisation.

Even when sufficient eligible trusted-circle members support a
request, DeepProof does not represent their collective support as
an authorisation from the expected sender.

The backend evaluates evidence using the applicable policy snapshot,
request state, eligibility requirements and timing conditions.

---

## Midnight Integration

DeepProof integrates Midnight technology to support privacy-preserving
corroboration verification.

Zero-knowledge proofs allow relevant verification conditions to be
demonstrated without unnecessarily disclosing the underlying
private witness information.

The integration includes:

- Corroboration credential handling.
- Request-bound proof generation.
- Proof verification.
- Trusted-circle eligibility enforcement.
- Historical proof evidence preservation.
- Integration with the backend policy evaluation process.

Midnight proof generation and verification were exercised during
the integrated application validation.

The final system does not treat a simulated proof as equivalent
to a genuine verified proof.

Private witness material, provisioned runtime files and other
sensitive local configuration are excluded from this repository.

---

## Cardano Integration

### 11.1 Purpose of Cardano in DeepProof

DeepProof integrates Cardano as a decentralised verification layer for validation receipts. DeepProof allows independent validation of blockchain evidence that a particular receipt commitment has been registered, reducing dependency on the application database being the sole point of integrity assurance.

After a request finishes, DeepProof constructs a verification receipt and creates a salted cryptographic commitment that represents what it contains. This commitment is committed on the Cardano preprod network, enabling verification after that to ensure a receipt was not changed, but doesn’t require publishing the receipt in full on-chain.

Cardano supports three principal objectives as,
- Integrity assurance: Uses cryptographic commitment checking to identify whether receipt content has been changed or modified.
- Independent verification: Enables verification of the commitment registered on blockchain against transaction metadata.
- Privacy preservation: Protects private request information, identities and verification evidence from being on-chain or accessible for any purposes other than what is necessary.

Cardano has no authority to make any decisions about whether a particular request was or is not approved, or whether corroboration evidence satisfies the applicable policy. These decisions remain the responsibility of the backend policy engine. Midnight verifies applicable cryptographic proofs. Thus, the registration failure does not influence the original verification result. (ByteBunch, 2026).

### 11.2 Cardano Network and Service Architecture

DeepProof uses the Cardano preprod test network in order to show use of blockchain for receipt management and independent verification of receipt commitment, without relying on actual transactions on the cardano main network.
The integration with Cardano is represented by a separate service built in Node.js, TypeScript and Express. The service utilizes mesh SDK and Blockfrost for interacting with the Cardano network, while maintaining a separate SQLite database for persistent receipt generation and recovery records of transactions.

**Table 11.1: Cardano Service Architecture and Technologies**

| Component | Technology/ Configuration | Responsibility |
| --- | --- | --- |
| Blockchain network | Cardano preprod | On-chain receipt commitment registration |
| Service runtime | Node.js | Execution of blockchain integration operations |
| Programming language | TypeScript | Type-safe service implementation |
| API framework | Express | Communication with the Python backend |
| Blockchain SDK | Mesh SDK | Transaction construction and wallet integration |
| Blockchain provider | Blockfrost | Transaction submission and blockchain data retrieval |
| Persistent storage | SQLite | Receipt registration and recovery-state preservation |
| Service port | 3001 | Cardano service communication endpoint |
| Transaction metadata label | 2026 | Identification of DeepProof commitment metadata |

Note: Architecture and configuration derived from the DeepProof implementation and final system integration summary (ByteBunch, 2026).

The python backend interacts with the Cardano service via authenticated API calls. The separation enables application level verification and transaction processing with the blockchain to be handled independently. These records provide durable registration records and support transaction reconciliation and recovery following service interruptions.

The Cardano service does not determine verification reserved from the original outcome. Its responsibility is to store the result and independently validate the cryptographic commitment corresponding to the receipt completed.

### 11.3 Blockfrost and Wallet Integration

DeepProof utilizes Blockfrost for its blockchain connectivity and employs the Mesh SDK to interface with its Cardano wallet and perform transaction operations. The Cardano service uses its preproduction wallet to build, sign and submit transactions including receipt commitments.All wallet operations are managed via the service rather than the user of the application. This allows users to review requests and obtain blockchain-backed receipts without the need to have a personal cardano wallets.
Each service has provisioned the Blockfrost project identifier, the wallet mnemonic and service authentication tokens through secure environment configurations. These credentials are excluded from the public repository. Wallet or provider failures are handled independently of the authoritative request outcome, and this ensures that the blockchain availability does not determine whether the request was legitimately authorised.(ByteBunch, 2026).

### 11.4 Receipt Construction and Commitment Generation

Once a request is finalised, DeepProof generates a structured verification receipt containing the authoritative outcome and associated evidence. The receipt provides a record of the outcome which can be subsequently verified independently.

The receipt is organized into an inner receipt and an accompanying verification envelope.

| Component | Contents |
| --- | --- |
| Receipt identity | Receipt version, receipt identifier and request identifier |
| Request binding | Original request hash |
| Outcome information | Final outcome, reason code and applicable policy version |
| Verification evidence | Accepted signed evidence and associated historical acceptance information |
| Timestamp | Receipt creation time |
| Verification envelope | Cryptographic salt and Cardano registration information |

The inner receipt is canonicalized using JSON Canonicalization Scheme (JCS), As described in RFC 8785, to ensure the consistent cryptographic representation in the backend Python and TypeScript Cardano service (Rundgren et al., 2020).
A secure cryptographic 32 byte salt is generated for each receipt and used to produce the commitment which is calculated as:
C = Hex(SHA-256(P ∥ S ∥ JCS(R)))
- C - The hexadecimal receipt commitment
- P - The domain separator DeepProof:receipt:v1:
- S - The 32-byte salt
- R - The inner receipt
- || - Byte concatenation

The salt is represented externally as 64 lowercase hexadecimal characters and decoded into original bytes before hashing. Cardano registration information is not included in the commitment calculation, allowing the registration status to be updated without modifying the original receipt commitment. (ByteBunch, 2026).

### 11.5  Transaction Metadata and Blockchain Registration

DeepProof records receipts via the Cardano preproduction network through the use of transaction metadata. The implementation utilises metadata label 2026 And metadata version 1 to indicate the receipts’ commitment format

| Metadata element | Value |
| --- | --- |
| Metadata label | 2026 |
| Version field (v) | 1 |
| Commitment field (hash) | 64 character lowercase hexadecimal SHA-256 commitment |
| Blockchain network | Cardano Preprod |

The registration process involves constructing the receipt commitment, preparing and signing a Cardano transaction, submitting the transaction and confirming that the metadata was recorded properly using blockchain provider services.

The transaction identifier and registration status are subsequently associated with the receipt that was stored. The interface provides the link to the corresponding Cardano explorer transaction with the receipt interface. The only metadata that includes application specific data is the receipts commitment and metadata version while any sensitive user details, identities, signed evidence and the private proof material stays off chain (ByteBunch, 2026).

See [Cardano and Receipt Verification Testing](#138-cardano-and-receipt-verification-testing) for the recorded validation results.

### 11.6   Receipt  Persistence and Transaction  Recovery

DeepProof maintains durable receipt and recovery records in the application database and in a separate Cardano receipt database. Separating them allows authoritative verification outcomes to remain available  even if there is a disruption with receipt construction or blockchain registration.

In its recovery architecture the system preserves original finalization record and receipt identity. Once receipts have been constructed, the receipts content is stored along with the cryptographic salt and commitment is retained for subsequent registration AND transaction reconciliation process.

Cardano service maintains records of submitted transaction information and wallet operation ownership to make recovery process efficient without generating unnecessary replacement transactions. A background recovery process scans through eligible pending receipts recoveries at 30 second intervals. The existing transaction and commitments are reconciled before any further registration of the transaction is attempted. In cases where transactions cannot be reconciled automatically they may need intervention. Receipt recovery does not change or reverse a finalised verification outcome (ByteBunch, 2026).

### 11.7  Failure Handling and Duplicate Prevention

The Cardano integration implements durable tracking of submissions and idempotent receipt registration to minimize the possibility of submitting duplicate blockchain transactions.

**Table 11.2: Cardano Receipt Registration Statuses**

| Registration status | Description |
| --- | --- |
| Pending | Registration has not yet been conclusively confirmed |
| Confirmed | The receipt commitment has been successfully registered and confirmed |
| Failed | A registration failure has been recorded |
| Unavailable | Registration cannot currently be established or completed through the available service |

Duplicate prevention is implemented through persistent receipt identities, unique request and commitment associations, transaction identifiers, durable submission intents and ownership safeguards for wallet operations. If a transaction results in an undefined response, the system makes an attempt to reconcile existing transactions instead of initiating another transaction. Operations that could not be resolved are stored until the system can confirm their state.
Such controls allow the system to maintain receipt Integrity, prevent conflicting wallet operations and cut unnecessary transaction fees. All registration related failures on the blockchain remain separated from the initial verification outcome. (ByteBunch, 2026).

### 11.8  Independent Receipt Verification

DeepProof offers authorized receipt history, secure receipt retrieval, portable JSON exports, and independent verification options. Only the authenticated users can verify provided portable receipts, without accessing a private receipt history for any other user.

To independently validate a receipt, the POST /api/receipts/verify endpoint is used. The backend evaluates the supplied receipt and supporting evidence, historical records and Cardano commitment

**Table 11.3: Receipt Verification Checks and Backend-Derived Validity Fields**

| Verification field | Category | Purpose |
| --- | --- | --- |
| signatureValid | Independent check | Verifies the cryptographic signatures associated with the evidence |
| requestBindingValid | Independent check | Establishes binding to the original request and applicable challenge context |
| validWhenSigned | Independent check | Evaluates historical identity and device trust at the signing time |
| trustedNow | Independent check | Evaluates current identity and device trust |
| cardanoCommitmentValid | Independent check | Compares the calculated receipt commitment with the commitment recorded on Cardano |
| historicalAcceptanceValid | Independent check | Evaluates historical evidence acceptance against applicable trust, eligibility and policy records |
| outcomeConsistencyValid | Independent check | Determines whether the recorded outcome is consistent with authoritative request, policy and evidence information |
| midnightHistoricalProofValid | Backend derived field | Evaluates historical genuine midnight proof records associated with accepted corroboration evidence |
| overallReceiptValid | Backend derived field | Provides the authoritative aggregate receipt validity result |

Verification results use true, false or null values. The frontend categorises these results as passed, failed, unavailable or not applicable, depending on the evidence and verification requirements. Device trust is assessed independently from historical receipt validity therefore, a receipt can be still considered valid even if a device connected to its historical evidence is compromised. The valid receipt confirmed that the integrity and consistency of the recorded verification outcome rather than implying the initial request was directly authorised.  (ByteBunch, 2026).

### 11.9 On-Chain and Off-Chain Data

The DeepProof implements a hybrid storage architecture to address the requirement of independent verification while also maintaining data privacy and transparency associated with blockchain. Private application data is kept within secure off-chain storage, while public blockchain transparency is facilitated via Cardano’s public Commitment to the receipt.

| Data element | On-chain | Off-chain |
| --- | --- | --- |
| Receipt commitment | Yes | Yes |
| Metadata version | Yes | Yes |
| Transaction identifier | Public blockchain identifier | Yes |
| Receipt content | No | Yes |
| Request information | No | Yes |
| User and device identities | No | Yes |
| Signed verification evidence | No | Yes |
| Receipt salt | No | Yes |
| Midnight proofs and private witness material | No | Protected storage |
| Policy historical trust records | No | Yes |
| Registration and recovery records | No | Yes |

In a standard Cardano transaction the public visibility of transaction information including identifier, inputs, outputs and transaction fees, remain publicly accessible via the blockchain.

The salted receipts commitment enables integrity verification without the need to publish the content of the receipt. It is not being seen as an encryption or a substitute for the access control and secure off-chain storage mechanisms.  As such there is a requirement to properly manage portable receipt files as they contain verification information deliberately excluded from the blockchain (ByteBunch, 2026).

### 11.10 Cardano Validation and Limitation

The final integrated Cardano service underwent automated validation and live preproduction blockchain testing.

**Table 11.4: Cardano Integration Validation Results**

| Validation activity | Recorded result |
| --- | --- |
| Cardano service tests | 26 passed |
| TypeScript validation | passed |
| Cardano service build | passed |
| Confirm the live receipt registration | 10 |
| Unique transaction hashes | 10 |
| Completed application recovery records | 10 |
| Unresolved submission intents | 0 |
| Automatic receipt registration recovery | Successfully demonstrated |
| Historical verification following device compromise | Successfully demonstrated |

The results indicate that receipt registration was successfully carried out, along with independent verification and secure durable recovery. However there is still dependency on network Blockfrost and wallet availability and uncertain transactions would require operator reconciliation.
An audit of the dependencies found eight moderate and three High severity Cardano dependency issues needing  further remediation and testing. The validation confirms that prototype functionality was demonstrated within the tested environment, but it has not been proven to mainnet readiness or production security certification. (ByteBunch, 2026).

### 11.11 Comparison Between Midnight and Cardano

Midnight and Cardano contribute to cryptographic functionality through DeepProof. Midnight supports privacy preserving corroboration proof operations, while Cardano offers independent verification of receipt integrity through blockchain commitments.

**Table 11.5: Comparison of Midnight and Cardano Integration in DeepProof**

| Aspect | Midnight | Cardano |
| --- | --- | --- |
| Primary purpose | Privacy preserving corroboration verification | Receipt integrity and blockchain anchoring |
| Cryptographic mechanism | Zero knowledge proofs | Salted SHA-256 commitments and blockchain transactions |
| Workflow stage | Corroboration proof generation and verification | Following authoritative request finalisation |
| Main input | Credential witness and request bound proof context | Canonical receipt and cryptographic salt |
| Main output | Verified proof result | Registered receipt commitment and transaction identifier |
| Privacy contribution | Limits disclosure of private witness information | Avoids publishing sensitive receipt contents |
| Integration component | Genuine Midnight proof runtime | Cardano receipt service |
| Verification responsibility | Establishes applicable proof validity | Establishes consistency with the registered commitment |

Neither integration independently determines the final request outcome. The backend is the only component responsible for authentication, device trust, eligibility, policy evaluation and finalisation.

Together, Midnight and Cardano provide complementary privacy and integrity mechanisms which provide strengths to the verification architecture but at the same time not assuming corroboration as direct sender authorization.  (ByteBunch, 2026).

### Receipt Commitment Summary

DeepProof uses the Cardano Preprod network to register cryptographic
commitments associated with final verification receipts.

The blockchain acts as an independently verifiable commitment layer
rather than a public storage location for sensitive request details.

### Receipt Commitment

DeepProof generates a salted, domain-separated SHA-256 commitment
over a canonically serialised receipt.

```text
SHA-256(
    UTF8("DeepProof:receipt:v1:")
    || random_32_byte_salt
    || RFC8785_JCS(receipt)
)
```

The commitment is registered using Cardano transaction metadata.

The metadata contains the commitment version and commitment hash,
rather than the complete private verification receipt.

### On-Chain and Off-Chain Data

| On-Chain | Off-Chain |
| --- | --- |
| Receipt commitment hash | Complete verification receipt |
| Commitment version | Request details |
| Cardano transaction record | User and device information |
| Public blockchain confirmation | Signed evidence |
| | Receipt salt and private verification context |

### Registration and Recovery

The Cardano service includes safeguards for durable submission
tracking, transaction verification and receipt recovery.

The integrated validation included genuine Cardano Preprod
transactions and confirmed receipt registrations.

Cardano wallet credentials, service authentication tokens and
private environment configuration are not included in the repository.

---

## Security and Privacy

### 8.1 Authentication and Authorization

DeepProof keeps authentication and authorisation functions separated in order to secure application resources and verification operations. Authentication involves establishing identity of a user through account credentials and authentication session, while authorisation determines if a user is permitted to perform a specific operation.

The access control includes circle membership, assigned permissions, trust of devices and request specific responsibilities. All the processes related to membership approvals, sender decisions and corroboration submissions that involve confirming server side validation of access rules and conditions.

DeepProof does not use only frontend authorisation but relies upon the backend to carry out authorisation steps. Operations that fail mandatory identity or permission checks are refused, which will help reduce risk of unauthorised access or manipulation of verification results (ByteBunch, 2026).

### 8.2 Password and Session Security

DeepProof protects account passwords using Argon2id, a memory hard password hashing algorithm which raises the computational cost of password cracking attacks. All passwords are stored as salted cryptographic hashes rather than in plain text. Authenticated sessions use opaque bearer tokens generated using 32 random bytes. In the application database it is only token hashes which are retained reducing the exposure of active session credentials if stored session records are compromised.

**Table 8.1: Password and Session Security Parameters**

| Security Parameter | Implemented Value |
| --- | --- |
| Password hashing algorithm | Argon2id |
| Password length | 15-256 characters |
| Memory cost | 64 MiB |
| Time cost | 3 iterations |
| Parallelism | 1 |
| Salt length | 16 bytes |
| Password hash length | 32 bytes |
| Session token randomness | 256 bits |
| Session lifetime | 3600 seconds (1 hour) |
| Session token hashing | SHA-256 |

Note: Parameters derived from the DeepProof password and account security implementation (ByteBunch, 2026).

The backend also verifies the session expiration, revocation status, authentication version and applicable device binding before access is granted. Logging out revokes the relevant session, whereas changing a password will invalidate any active sessions for that account.

### 8.3 Device Based Trust

DeepProof provides device based trust as an additional layer of security control in conjunction with account authentication. Devices are registered to user identities and their trust status is evaluated during sensitive verification operations.
The device registry consists of following four trust states as,ACTIVE, SUSPENDED, COMPROMISED and REVOKED. Trust changes are tracked and recorded with effective timestamps, enabling the system to evaluate trust based on both historical and real-time data.

This distinction enables previously signed evidence to be assessed against the device’s trust status at the original signing time even if the device is flagged as compromised, The current trust status of the device is evaluated separately from its historical trust status at the time of signing.ByteBunch, 2026).

### 8.4 Digital Signatures

DeepProof uses Ed25519 digital signatures to authenticate device associated verification evidence or payload associated with a device and to prevent unauthorized modifications to a signed payload. To ensure consistent byte representation of a payload before the signature is computed and verified, a canonicalisation procedure is performed according to RFC 8785.

Any decision about direct sender and corroboration are signed using a private key and verified using the corresponding registered public key. Base64 encoded digital signatures are used to store the signatures and transmission. Invalid signatures, missing public keys and inconsistent key material result in signing or verification failure.

**Figure 3: Digital Signature Generation and Verification Diagram**

![Figure 3: Digital Signature Generation and Verification Diagram](docs/images/digital-signature-verification.jpeg)

Developed from the DeepProof device signing and signature verification implementation (ByteBunch, 2026)

The current implementation uses an internal server-side service to perform device-associated signing using server-managed device keys. While genuine ED25519 cryptographic operations are performed, there is no use of a private key backed by hardware for storing the device private key locally. This illustrates the limitation of the prototype device security architecture.

### 8.5 Hashing and JSON Canonicalisation

DeepProof utilizes SHA-256 cryptographic hash functions to generate request hashes, challenge commitments and receipt commitments. All these procedures support data integrity by enabling modifications to protected information to be detected.

JSON payloads are canonicalised using the JCS protocol outlined in RFC 8785. The process is responsible for providing a deterministic format of JSON information order for hashing and signature purposes. (Rundgren et al., 2020).

The canonical JSON hashing process can be expressed as:

H=Hex(SHA-256(JCS(D)))

Where:
D            - original JSON data
JCS(D)   - The canonical UTF-8 representation of the data
SHA-256 - produces a 256-bit cryptographic digest
Hex         - converts the digest into a 64-character hexadecimal string

The python backend uses the rfc8785 library to canonicalize receipts whereas the TypeScript Cardano service leverages Json-canonicalize for the same purpose. In addition to this, receipt commitments also include a domain specific prefix and a 32 byte cryptographically generated salt. These methods support consistent cryptographic handling by the application and Cardano services. (ByteBunch, 2026)
RFC 8785 — JSON Canonicalization Scheme

### 8.6 Request and Challenge Binding

DeepProof links the verification evidence to its corresponding request and challenge in a way that ensures all the components of the verification evidence are associated to the specific request using unique identifiers, cryptographic request hashes and challenge commitments. This process prevents verification evidence from being associated with an unrelated request or challenge.
In addition, the decision made by the direct sender and Midnight corroboration proof submissions are both linked in respective verification contexts. Context binding fields of Midnight corroboration proofs include:
- Circle identifier
- Verification action
- Request identifier and request hash
- Challenge identifier and challenge commitment
- Policy version
- Selected corroboration response

Any submission having conflicting binding information is rejected. These mechanisms help reduce the chances of the evidence produced for one verification scenario being accepted as evidence against an unrelated challenge or inquiry, supporting evidence integrity and resistance to cross request replay attacks  (ByteBunch, 2026)

### 8.7 Replay and Duplicate Submission Protection

DeepProof uses request specific cryptographic binding, challenge expiration and the checking of the identity of a submitter to prevent replay attacks from occurring. Evidence of the verification must be consistent with the target request, challenge and policy context applicable at the time of the request.

Corroboration acceptance limits each authorized person to only one accepted corroboration per request to avoid an attempt for the same corroboration to be submitted again thereby increasing corroboration count artificially. Life cycle and eligibility checks are verified and updated again within the acceptance transaction to make sure submissions don't conflict with each other or any other ongoing processes at the time of the corroboration was submitted

The difference between the legitimate retry and the new submission lies in the idempotency and previous submission checks and previously accepted evidence is preserved and not counted again.

### 8.8 Credential Security and Private Witness Protection

DeepProof protects private witness data needed to create a Midnight proof using secure server-side storage. Credential commitments link private witness secrets with corresponding member credentials, without revealing Secrets at the time of a verification check.

Private witness data is encrypted with AES-256-GCM, thereby providing confidentiality and integrity protection.

**Table 8.2: Private Witness Security Parameters**

| Security Parameter | Implemented Value |
| --- | --- |
| Encryption algorithm | AES-256-GCM |
| Encryption key length | 256 bits |
| Private witness secret length | 32 bytes |
| Nonce length | 12 bytes |
| Authentication tag length | 16 bytes |
| Stored ciphertext length including authentication tag | 48 bytes |
| Additional authenticated data | Member ID, credential ID, credential commitment and version information |

Note: Parameters derived from DeepProof witness storage implementation (ByteBunch, 2026)

The witness store validates the credential commitment both prior to encryption and following decryption. The encryption key is kept in separate storage from the database and secured through limited file permissions and defined initialization steps If the required encryption key is missing or invalid, the system refuses to proceed rather than automatically recreating it.

Although the measures outlined above reduce the risk of witness material compromise, it should be noted that the prototype relies on local server-side key management rather than hardware-backed key storage. Also the security of the private witnesses depends on the backend integrity.

### 8.9 Historical Evidence Verification

DeepProof distinguishes validity of historical evidence from verification of trust of a current device. Receipt verification looks at the validity of signed evidence, association of the original receipt request and conditions under which evidence was accepted, and the outcome of verification from evidence.

When verifying evidence historically, DeepProof uses preserved information and trusted evidence to determine whether the acceptance was valid at the time given the relevant trust criteria.

**Table 8.3: Illustrative Historical and Current Trust Evaluation**

| Verification Condition | Example Result |
| --- | --- |
| Device trusted when evidence was signed | Yes |
| Original digital signature remains valid | Yes |
| Device subsequently reported as compromised | Yes |
| Historical device trust check | Passed |
| Current device trust check | Failed |

Note: Illustrative scenario based on DeepProof’s separate historical and current trust verification mechanisms  (ByteBunch, 2026)

Change in the device trust later does not automatically make prior evidence of legitimate reception invalid. But the presence of historical trust does not prove that receipt is valid, since it is also necessary to verify signature authenticity, request binding, historical acceptance, outcome consistency and blockchain commitment verification should also be considered.

When it is not possible to verify the historical information, an appropriate verification result is provided, instead of assuming receipt is valid.

### 8.10 Trust Boundaries and Fail-Closed Behavior

DeepProof establishes trust boundaries between frontend and backend application Midnight proof runtime, persistent storage and Cardano service. Client provided information is considered untrusted until authentication, authorisation and validation checks have been successfully performed

Application backend serves as an authoritative entity where decisions related to trust, identity, request processing lifecycle and policy enforcement occur. Private witness information only remains within the server side proof generation environment, while communication to Cardano needs its own authentication.

**Figure 4: DeepProof Security Trust Boundaries**

![Figure 4: DeepProof Security Trust Boundaries](docs/images/security-trust-boundaries.jpeg)

Developed from the DeepProof consolidated backend architecture and service authentication implementation (ByteBunch, 2026).

DeepProof uses fail-closed behavior for all security sensitive operations where any invalid authentication, proof binding inconsistency, unavailable verification dependency or missing mandatory configuration result in operation rejection rather than an assumed success scenario.

Deployment restrictions enforce the disabling of demo authentication, and the presence of an existing witness key and database parent directory, and the running of Midnight Runtime service and the availability of cardano service credentials.

### 8.11 Threat Model and Security Controls

The threat model used by DeepProof covers the risk relating to compromised identities, unauthorized access, verification evidence tampering, replay attacks and private witness exposure as well as the problem with the synchronization in the regression registration of the blockchain records. The security mechanisms used in the system are spread across authentication, policy checking, cryptographic verification as well as persistent storage

**Table 8.4: Threat Model and Implemented Security Controls**

| Identified Threat | Implemented Security Control |
| --- | --- |
| Password database compromise | Salted Argon2id password hashing |
| Session token exposure through database compromise | SHA-256 token hashing, session expiration and revocation |
| Unauthorised access | Server side authentication, membership and permission validation |
| Compromised devices | Device trust evaluation and historical trust records |
| Verification evidence tampering | Ed25519 signatures, canonicalisation and cryptographic hashing |
| Cross request replay attacks | Request hashes, challenge commitments and context bound proof validation |
| Duplicate corroboration | Member level acceptance restriction, idempotency and transactional revalidation |
| Private witness disclosure | AES-256-GCM encryption and restricted witness key storage |
| Invalid Midnight proofs | Cryptographic proof verification and policy context validation |
| Concurrent or conflicting submissions | Atomic database transactions and integrity constraints |
| Receipt manipulation | Salted SHA-256 commitments and independent blockchain commitment verification |
| Unauthorised Cardano service access | Separate bearer-token authentication |
| Duplicate blockchain registration | Durable submission records and transaction reconciliation |
| Missing or unavailable security dependencies | Fail-closed validation and operation refusal |

Threats are identified from the system architecture and mapped to security controls implemented in the DeepProof consolidated backend (ByteBunch, 2026).
This set of controls provides a defence in depth approach by combining identity validation, cryptographic tools, policy management, and database integrity mechanisms. At the same time some risks cannot be eliminated such as possible server compromise or key misplacement as well as the possibility of external Services failure.

### Security Controls Summary

DeepProof incorporates multiple complementary security mechanisms.

### Identity and Access Control

- Authenticated account sessions.
- Backend-authoritative identity validation.
- Trusted-device registration and approval.
- Device-bound session handling.
- Session invalidation following relevant security changes.
- Controlled access to requests and verification evidence.

### Cryptographic Verification

- Request-specific challenge binding.
- Digital signature verification.
- Canonical data serialisation.
- Request and challenge consistency checks.
- Historical acceptance evidence.
- Separation of historical validity and current device trust.

### Trusted-Circle Security

- Membership eligibility checks.
- Distinct corroborator requirements.
- Policy snapshots.
- Corroboration concern handling.
- Request expiry enforcement.
- Direct decision precedence.
- Controlled cancellation conditions.

### Privacy Protection

- Zero-knowledge corroboration proofs.
- Salted receipt commitments.
- Off-chain storage of sensitive receipt information.
- Exclusion of private credentials and witness material.
- Separation of public commitments from private evidence.

### Independent Receipt Verification

Receipt verification evaluates applicable conditions including:

- Signature validity.
- Request binding validity.
- Historical device trust.
- Current device trust.
- Historical acceptance validity.
- Outcome consistency.
- Cardano commitment validity.
- Historical Midnight proof validity where applicable.

The verification interface distinguishes applicable, unavailable
and non-applicable verification conditions.

---

## Technology Stack

| Layer | Technologies |
| --- | --- |
| Frontend | React, TypeScript, Vite |
| User Interface | CSS, Lucide React |
| Backend | Python, FastAPI, Uvicorn |
| Data Validation | Pydantic |
| Database | SQLite |
| Cryptography | Python Cryptography, SHA-256, RFC 8785 |
| Password Security | Argon2 |
| Zero-Knowledge Technology | Midnight |
| Blockchain | Cardano Preprod |
| Cardano Service | Node.js, TypeScript, Express, Mesh SDK |
| Blockchain Connectivity | Blockfrost |
| Backend Testing | Pytest |
| Frontend Testing | Vitest, React Testing Library, Node.js Test Runner |
| Version Control | Git and GitHub |
| Interface Design | Figma |

---

## Repository Structure

```text
DeepProof/
|
|-- api/                     API endpoints and integration
|-- app/                     Application foundation and services
|-- decisions/               Signed decision verification
|-- request_management/      Requests and challenge lifecycle
|-- policy/                  Policy evaluation and Midnight integration
|-- shared/                  Shared backend functionality
|
|-- frontend/                React and TypeScript application
|   |-- src/
|   |   |-- assets/
|   |   |-- components/
|   |   |-- context/
|   |   |-- hooks/
|   |   |-- pages/
|   |   |-- services/
|   |   |-- styles/
|   |   |-- types/
|   |   `-- utils/
|   |-- docs/
|   |-- tests/
|   |-- package.json
|   `-- package-lock.json
|
|-- cardano/                 Cardano receipt service
|   |-- cardano-server.ts
|   |-- cardano-wallet.ts
|   |-- receipt-commitment.ts
|   |-- receipt-registration.ts
|   |-- receipt-verification.ts
|   |-- receipt-store.ts
|   |-- .env.example
|   |-- package.json
|   `-- package-lock.json
|
|-- docs/                    Technical and integration documentation
|-- tests/                   Backend regression and integration tests
|
|-- deployment.py            Deployment entry point
|-- main.py                  Application entry point
|-- recover_receipts.py      Receipt recovery functionality
|-- requirements.txt         Validated Python dependencies
|-- requirements-local.txt
|-- pytest.ini
|-- .gitignore
|-- .gitattributes
|-- LICENSE
`-- README.md
```

The structure separates application responsibilities rather than
organising the final implementation by individual team member.

Historical development branches retain the original contribution
and integration history.

Generated dependencies, private runtime configuration, local
databases and sensitive credentials are intentionally excluded.

---

## System Integration and Deployment

### 12.1 Integration Between System Components

DeepProof includes a frontend built on React and TypeScript as well as Python FastAPI backend, along with real Midnight proof runtime and cardano receipt functionality. The frontend provides authenticated user interaction, while the backend takes control of the application state, security, policy evaluation and request finalisation. Midnight supports privacy preserving Corroboration and Cardano offers receipt Commitment registration and independent verification.

The final integration is using authenticated account systems, proof generation using actual cryptography and Cardano preprod transaction logs. (ByteBunch, 2026).

### 12.2 Service Dependencies and Communication

DeepProof operates through four principal services.

**Table 12.1: DeepProof Service Architecture and Communication Ports**

| Service | Technology | Port | Responsibility |
| --- | --- | --- | --- |
| Frontend | React, TypeScript, Vite | 5173 | User interaction |
| Backend | Python, FastAPI | 8000 | Authoritative application processing |
| Midnight | Genuine proof runtime | 6300 | Proof generation and verification |
| Cardano | Node.js, TypeScript, Express | 3001 | Receipt registration and verification |

The frontend communicates with the backend through authenticated REST APIs using supported browser or bearer-token authentication. The backend coordinates Midnight proof process and communicates with the Cardano service via an authenticated HTTP endpoint. Both the application and the Cardano services run on separate SQLite databases, the listed ports represent the tested validated local integration environment.(ByteBunch, 2026).

**Figure 5: DeepProof Integrated Service and Deployment Architecture**

![Figure 5: DeepProof Integrated Service and Deployment Architecture](docs/images/integrated-service-architecture.jpeg)

Authors' illustration based on the final DeepProof implementation.

### 12.3 Development Environment and Prerequisites

The final application was tested using Windows and WSL Ubuntu. Deployment requirements are presented in the table.

**Table 12.2: Development Environment and System Prerequisites**

| Requirement | Validated environment or purpose |
| --- | --- |
| Operating environment | Windows and WSL Ubuntu |
| Python | 3.14.4 |
| Node.js | 24.23.0 |
| npm | Dependency installation and builds |
| Git | Repository management |
| SQLite | Persistent data storage |
| Midnight runtime | Genuine proof operations |
| Cardano connectivity | Blockfrost credentials and preprod wallet |

The version of dependencies and the package lockfiles are maintained to ensure reproducible installation. Separate secure provision is required for private artifacts, witness keys and blockchain credentials.(ByteBunch, 2026).

### 12.4 Frontend and Backend Setup

The integrated application is obtained from the official DeepProof Github repository
Repository retrieval

Backend setup
On windows Powershell, the virtual environment is activated using
.venv\Scripts\Activate.ps1.

Frontend setup

See [Getting Started](#getting-started) for complete clone, installation and startup commands.

The backend utilizes the Python requirements defined, while the frontend uses the package lockfile in order to install dependency versions in a consistent way. The runtime configuration needs to be properly configured before starting the integrated application.(ByteBunch, 2026).

### 12.5 Database Initialisation

DeepProof maintains individual SQLite databases for storing application state and Cardano receipts registration with their locations defined by DEEPPROOF_DB_PATH and DEEPPROOF_RECEIPT_DB_PATH, respectively.

Application State database schema is configured by the application during construction, whereas cardano receipt database is managed by the corresponding Cardano service itself. Persistent data should remain consistent across all sessions to be able to use the historical evidence, receipts integrity and recovery transactions from previous ones. Automated testing is conducted using isolated databases while final integrated validation uses persistent application states and actual Cardano preprod transactions.(ByteBunch, 2026).

### 12.6 Midnight Runtime Configuration

The genuine Midnight integration requires separately provisioned components of runtime, including:
- Proof generation worker and generated contract artifacts
- Proving and verification artifacts
- Native verification executable
- Compatible node.js runtime and midnight proof service
- Protected witness encryption key

The runtime directory and witness key are configured through DEEPPROOF_MIDNIGHT_ROOT and DEEPPROOF_WITNESS_KEY_PATH.

Runtime integrity checks must succeed prior to enabling genuine proof function. Missing or incorrectly defined dependencies prevent the verification process from proceeding, preserving fail-closed behaviour.

### 12.7 Cardano Service Configuration

The Cardano service is installed and validated independently from the Python backend

**Table 12.3: Cardano Service Configuration Parameters**

| Environment variable | Purpose |
| --- | --- |
| BLOCKFROST_PROJECT_ID | Blockfrost provider credential |
| CARDANO_WALLET_MNEMONIC | Dedicated preprod wallet |
| DEEPPROOF_CARDANO_SERVICE_TOKEN | Service authentication |
| DEEPPROOF_RECEIPT_DB_PATH | Persistent receipt database location |

Once the configuration and compilation are complete, the service is initiated using npm start and accessible at http://127.0.0.1:3001.

The service authentication token must match the backend configuration. Actual credentials, populated environment files and live databases should not be exposed in the public repository.(ByteBunch, 2026).

### 12.8 Environment Variables and Secure Configuration

The operational configuration is separated from the application source code in DeepProof. The configuration variables of the main backend are presented in the table below.
**Table 12.4: Backend Environment Variables and Configuration Requirements**

| Environment variable | Purpose |
| --- | --- |
| DEEPPROOF_DB_PATH | Application database path |
| DEEPPROOF_MIDNIGHT_ROOT | Midnight runtime directory |
| DEEPPROOF_WITNESS_KEY_PATH | Protected witness key file |
| DEEPPROOF_CARDANO_SERVICE_TOKEN | Cardano service authentication |
| DEEPPROOF_ALLOWED_REQUEST_TYPES | Supported request types |
| DEEPPROOF_SUPPORTED_CURRENCIES | Supported currencies |
| DEEPPROOF_RECIPIENT_REQUIRED_TYPES | Request types requiring recipient information |
| DEEPPROOF_DEMO_AUTH | Demonstration authentication control |

The final configuration includes money and other request types, both LKR and USD currencies, and mandatory fields for recipient information in the monetary request. The development entry point validates configuration values and paths and rejects enabled demonstration authentication. Private credentials and the cryptographic key needs to be securely provisioned outside of the repository (ByteBunch, 2026).

### 12.9 Application Startup and Health Checks

Following dependency installation and runtime configuration, the integrated services are started as presented below,

**Table 12.5: Application service startup operation**

| Component | Startup operation |
| --- | --- |
| Midnight | Start the provisioned genuine proof runtime |
| Cardano | Execute npm start from the Cardano directory |
| Backend | Execute python deployment.py from the repository root |
| Frontend | Execute npm run dev from the frontend directory |

The backend runs with a single application worker on port 8000. The service status can be verified via these endpoints

**Table 12.6: Application health check endpoints**

| Service | Endpoint |
| --- | --- |
| Backend | http://127.0.0.1:8000/health |
| Cardano | http://127.0.0.1:3001/health |

Health endpoints related to Cardano require service authentication. The backend keeps up with a receipt recovery worker at 30 second basis. The health checks confirm only the basic availability while the readiness to serve involves testing the functions of authentication, Midnight processing and Cardano registration among others. (ByteBunch, 2026).

### 12.10 Development, Demonstration and Normal Application Environment

The DeepProof separates development activities from its final integrated demonstration and standard application deployment.

**Table 12.7: DeepProof Application Operating Environments**

| Environment | Characteristics |
| --- | --- |
| Development and testing | Isolated components, preview interfaces and temporary databases |
| Final demonstration | Actual accounts, normal system time, genuine Midnight proofs and live Cardano  preprod transactions |
| Normal application | Authoritative backend services, persistent storage and protected configuration |

A separate integrated demonstration environment, which enabled the feature of identity switching and clock and reset operations, was not included within the final scope.
In normal deployment, the demonstration authentication is not available. The final product remains a hackathon prototype rather than a certified production system.(ByteBunch, 2026).

### 12.11 Troubleshooting

Deployment issues must be resolved without compromising the verification process or persistent application records.

**Table 12.8: Common Deployment Issues and Troubleshooting Actions**

| Issue | Recommended action |
| --- | --- |
| Backend startup failure | Check configuration, paths and dependencies |
| Frontend connectivity failure | Verify backend availability on API configuration |
| Authentication failure | Check credential, session validity and device trust |
| Midnight proof unavailable | Verify runtime integrity, witness configuration and credential readiness |
| Cardano authentication failure | Confirm matching service authentication tokens |
| Pending Cardano registration | Check provider connectivity, wallet availability and transaction status |
| Unresolved receipt recovery | Inspect durable records and perform controlled reconciliation |
| Database initialization failure | Verify database paths, permissions and compatibility |

Any pending transaction must not be resubmitted automatically, the historical records, the submission intents and the security controls must remain throughout the troubleshooting process.ByteBunch, 2026).

### 12.12 Open-source Licensing and Third-Party Dependencies

DeepProof is distributed via the Apache License, Version 2.0 as referenced in the root licence file in the repository (Apache Software Foundation, 2004; Team ByteBunch, 2026).

**Table 12.9: Principal Third-Party Dependencies**

| Component | Dependencies |
| --- | --- |
| Backend | FastAPI, Uvicorn. Pydantic |
| Cryptography | Cryptography, Argon2-cffi, RFC 8785 canonicalisation library |
| Frontend | React, React Router, TypeScript, Vite |
| Cardano | Mesh SDK, Express, dotenv, json-canonicalize |
| Testing | Pytest, HTTPX, Vitest, Testing Library, Playwright |
| Midnight | Separately provisioned genuine proof runtime |

Third-party components are subject to their respective licenses and attribution requirements.

The last dependency audit report identified the following issues.

**Table 12.10: Final Dependency Security Audit Results**

| Dependency category | Recorded findings |
| --- | --- |
| Python | No known vulnerabilities returned for 30 audited packages |
| Frontend development | 1 low |
| Frontend production | 0 reported |
| Cardano | 8 moderate, 3 high |
| Critical findings | 0 reported |

The specific dependency versions were used during submission. Outstanding findings require further remediation and regression testing before deploying it into production.ByteBunch, 2026).

---

## Getting Started

### Prerequisites

The integrated validation environment used:

- Python 3.14.4
- Node.js 24.23.0
- npm
- Git
- A compatible Linux or WSL environment for the provisioned Midnight runtime
- Cardano Preprod connectivity
- Securely provisioned application and blockchain configuration

### 1. Clone the Repository

```bash
git clone https://github.com/CoinCeylon/DeepProof.git
cd DeepProof
```

During final submission review, the validated integration branch
can be selected using:

```bash
git checkout integration/final-system
```

After the final integration pull request is merged, the official
assessment version will be available on `main`.

### 2. Install Backend Dependencies

```bash
python -m venv .venv
```

Linux / WSL:

```bash
source .venv/bin/activate
```

Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

Install the validated dependencies:

```bash
python -m pip install -r requirements.txt
```

### 3. Install Frontend Dependencies

```bash
cd frontend
npm ci
```

### 4. Install Cardano Service Dependencies

From the repository root:

```bash
cd cardano
npm ci
```

### 5. Configure the Runtime

Before starting the complete application, securely provision the
required environment variables, databases, Midnight runtime,
witness material and Cardano Preprod configuration.

Use the following documentation:

- [Deployment Guide](docs/DEPLOYMENT_GUIDE.md)
- [Cardano Service Guide](cardano/README.md)
- [Cardano Environment Template](cardano/.env.example)

Never commit actual wallet mnemonics, service tokens, private
keys, witness material or populated environment files.

### 6. Build and Start the Services

The integrated application uses the following local service ports:

| Service | Port |
| --- | --- |
| Frontend | 5173 |
| FastAPI Backend | 8000 |
| Cardano Receipt Service | 3001 |
| Midnight Proof Server | 6300 |

Frontend (from the repository root, in a separate terminal):

```bash
cd frontend
VITE_DEEPPROOF_BROWSER_AUTH=1 npm run dev
```

Windows PowerShell:

```powershell
cd frontend
$env:VITE_DEEPPROOF_BROWSER_AUTH = "1"
npm run dev
```

Open http://localhost:5173/ after the backend and required services are running. Use the browser authentication configuration in the deployment guide on the backend as well.

Cardano service, after secure configuration:

```bash
cd cardano
npm run build
npm start
```

Backend and Midnight startup must follow the deployment guide
and the securely provisioned runtime configuration.

> **Deployment note:** Dependency installation alone does not
> establish a complete working deployment. Genuine Midnight
> and Cardano functionality requires additional runtime
> provisioning and secure configuration.

---

## Testing and Validation

### 13.1 Testing Strategy

Verification and testing were a crucial component in the development process of DeepProof because the trusted-circle request verification is security sensitive. Apart from being correct, the system must also be secure and provide authentication, verifier of cryptographic evidence, policy enforcement, trust preservation, and integrity of receipts guaranteed by Blockchain.

A multilayered testing approach has been taken to test individual components, subsystem interactions and whole application processes. The strategy included automated unit, integration, regression testing, manual browser testing, security validation and live cryptographic and blockchain testing.

Testing techniques were both positive and negative, to ensure valid operations are correctly processed, and malformed inputs, actions not authorized, cryptographic evidence not existing and invalid lifecycle transitions are blocked.

The last stage of validation also verified dependency compatibility, source-code integrity, private configuration isolation, and deployment readiness in the configured local environment.

#### 13.1.1 Testing Objectives

The main goals of the test approach were to ensure the functional correctness, security enforcement, reliability and consistency within the integrated DeepProof system. The main aim of the testing strategy was to ensure the functional correctness, Security enforcement, Reliability and consistency of the integrated DeepProof system.

**Table 13.1 – Testing objectives**


| ID | Objective |
| --- | --- |
| TO-1 | To ensure that each individual system component is correct in its function. |
| TO-2 | Ensure front, back and external service communication. |
| TO-3 | Make sure that restrictions on authentication, authorization and devices are respected. |
| TO-4 | Validate creation of requests, challenge management, expiry and cancellation. |
| TO-5 | Check cryptographic signatures, request historical and binding evidence integrity. |
| TO-6 | Review policy-based decision making and corroborator eligibility. |
| TO-7 | Check that proof generation and verification are actualized as “midnight”. |
| TO-8 | Validate Cardano receipt registration, independent receipt verification. |
| TO-9 | Assess handling of failure, recovery and simultaneous submissions. |
| TO-10 | Look for regressions during system integration. |
| TO-11 | Check the compatibility of dependencies and final distribution integrity. |
| TO-12 | Set up traceability from the requirements to the implemented functionality and to the validation evidence |

#### 13.1.2 Multi-Layered Testing Approach

A multi-layer testing strategy was used. Each layer has focused on a particular facet of correctness of the system, gradually moving from individually validated components to completed system integration and eventual system release validation.

**Table 13.2 – Testing levels and their application**


| Testing level | Objective |
| --- | --- |
| Unit testing | Individual functions, validation rules, data transformations and cryptographic utilities. |
| Component testing | Component reaction, form, dialogs, navigation and verification-state presentation. |
| API testing | Endpoint behavior, authentication, response schemas and error handling. |
| Database testing | Preserving data, transactions and historical evidence. |
| Integration testing | Application module communication with external services. |
| Security testing | Access control, device trust, signature verification and evidence binding. |
| Policy testing | Eligibility, corroboration requirements, expiration, and determination of eligibility. |
| Live cryptographic testing | Generative Proof and native verification (true midnight). |
| Blockchain testing | Cardano Preprod Registration and Commitment verification. |
| Ent-to-end testing | Use real application accounts to complete workflows. |
| Regression testing | Preservation of previously validated functionality following integration changes. |
| Release validation | Dependency compatibility, source integrity and distribution security. |

#### 13.1.3 Test Case Design Techniques

The expected behavior, invalid operations and security-sensitive boundary and range conditions were evaluated using several test case design techniques.

**Table 13.3 – Test case design techniques**


| Technique | Application | DeepProof example |
| --- | --- | --- |
| Positive testing | Valid operations | Responding to a properly formatted verification request. |
| Negative testing | Invalid or prohibited operations | Responding to a properly formatted verification request. |
| Boundary value analysis | Exact limits and boundary categories | Denying invalid authentication tokens. |
| Equivalence partitioning | Valid and invalid input categories | Not accepting submissions after the challenge has expired. |
| State transition testing | Valid lifecycle transitions | Comparing supported and unsupported currency format. |
| Contract testing | API request and response consistency | Not making cancelled challenges actionable. |
| Security invariant testing | Enforcement of mandatory security conditions | Not accepting answers with missing or incorrect identifiers. |
| Failure-path testing | Dependency and communication failures | Denying inconsistent device ownership and membership bindings. |
| Regression testing | Previously validated behavior | Avoiding unwanted automatic resubmission after network failure. |

It's being backed by the recorded frontend regression tests like monetary amount validation, authentication token validation, expiry boundaries, API response validation and cancellation handling.

#### 13.1.4 Testing Tools and Frameworks


| Tool | Purpose |
| --- | --- |
| pytest | Backend automated testing and regression validation |
| pytest-asyncio | Asynchronous backend testing |
| HTTPX | HTTP and API interaction testing |
| Node.js Test Runner | Frontend utility and API contract testing |
| Vitest | Automated React testing |
| React Testing Library | Component rendering and user interaction testing |
| TypeScript Compiler | Static type checking and interface validation |
| Vite | Frontend build validation |
| tsx | TypeScript-based Cardano test execution |
| SQLite integrity checks | Database consistency validation |
| Midnight proof runtime | Genuine proof generation and verification testing |
| Cardano Prepod | Live blockchain receipt validation |
| npm audit | JavaScript dependency vulnerability assessment |
| OSV | Python dependency vulnerability assessment |
| PowerShell | Automated test orchestration and evidence collection |
| SHA-256 | Source-code and runtime artifact integrity verification |

#### 13.1.5 Testing Acceptance Criteria

The following acceptance criteria were used to evaluate the prototype that was implemented:

- Fully successful automated regression testing.
- Properly applying authentication and authorization limitations.
- Denial of invalid cryptographic information.
- Ensure policy-based verification results are accurate.
- Historical trust and accepted evidence are preserved.
- Proof of successful proof validation.
- Receipted and verified cards successfully in Cardano preprod.
- Approved dependency versions are preserved.
- Not publishing private credentials and runtime configurations.
- Newspapers of unanswered findings and limits for implementation.
Successful validation with these criteria confirms correctness of the prototype in the tested environment. Does not mean formal security certification or production readiness.


### 13.2 Backend Regression Testing

Defects were not introduced to the existing working functionality by integrating the independently developed components of DeepProof into the application, so Backend regression testing was performed. The automated test suites tested backend services, API contracts, authentication, cryptography, policy enforcement, and data persistence.

To avoid interference with live databases for the applications and with private runtime configurations, the regression tests were performed in an isolated Linux environment using pytest.

**Table 13.5 Backend regression testing scope**


| Testing area | Validation coverage |
| --- | --- |
| Authentication and session management | Account authentication, session isolation and session invalidation. |
| Identity and device trust | Ownership, trust verification and restriction on use of compromised devices. |
| Trusted-circle management | Membership authentication, membership binding and access limitation. |
| Request and challenge management | Request creation, challenge binding, expiry and cancellation. |
| Signed decisions | Signature verification, payload integrity and duplicate acceptance prevention. |
| Corroboration | Conditions of evidence, eligibility and acceptance. |
| Policy enforcement | Thresholds for corroboration, direct decision precedence, outcome determination. |
| Receipt management | Commitment integrity & independent verification. |
| Recovery and persistence | Safeguards to ensure transaction consistency, historical evidence preservation and recovery. |

In the final regression process, the following security-related tests were found that needed further investigation, as the test runner's configuration of the temporary-directory requirement did not meet the requirement of the security fixture.

This has been solved by restoring the original temporary-directory naming scheme of pytest that does not require changes to application source code, test source code and security assertions. The following four tests were all passed after that.

**Table 13.6 Targeted security regression results**


| Test scenario | Expected result | Actual result | Status |
| --- | --- | --- | --- |
| Inconsistence device ownership | Refuse operation | Operation refused | Pass |
| Invalid membership-circle binding | Refuse invalid binding | Binding refused | Pass |
| Invalid device-owner binding | Refuse invalid binding | Binding refused | Pass |
| Global-only trust fallback | Prevent unauthorized trust fallback | Fallback prevented | Pass |

**Table 13.7 Final backend regression results**


| Validation metric | Recorded result |
| --- | --- |
| Previously successful regression tests | 8877 |
| Additional successful regression tests | 4 |
| Combined successful test executions | 8881 |
| Outstanding backend failures | 0 |
| Application source modified during correction | No |
| Security assertions removed | No |
| Final backend regression status | PASS |

The actual regression results showed that there were no unexpected failure results in the recorded automated tests when using the integrated backend. The total amount is not equal to the number of individually unique test cases, but a sum of successful test executions for the regression and targeted runs.


### 13.3 Frontend and Browser Testing

The functionality, usability and reliability of the React and TypeScript application were validated through frontend testing. Automated tests were setup with the Node.js Test Runner, Vitest and React Testing Library, with manual browser testing run to test the complete user flows in the integrated application.

The testing covered component behavior, form validation, navigation, authentication state, API response handling and the presentation of the verifying results. TypeScript type checking and production build validation was also done to look for compilation errors and interface inconsistencies.

**Table 13.8 Frontend and browser testing coverage**


| Testing area | Validation performed |
| --- | --- |
| Authentication | Login<br>Logout<br>Session handling<br>Protected navigation |
| Account management | Profile updates<br>Password changes<br>Session invalidation |
| Circle management | Invitation<br>Membership approval<br>Device approval |
| Form validation | Required fields<br>Invalid inputs<br>Submission restrictions |
| Request management | Request creation<br>Monitoring<br>Cancellation<br>Expiry |
| Decision submission | Confirmation<br>Rejection<br>Supporting responses<br>Concerns |
| API integration | Response validation<br>Error handling<br>Site-response prevention |
| Receipt verification | Receipt retrieval<br>Presentation of verification results |
| Device security | Compromised-device restrictions<br>Session revocation |
| Build compatibility | TypeScript compilation<br>Vite production build |

**Table 13.9 Final frontend validation results**


| Validation activity | Result |
| --- | --- |
| Vitest test files passed | 80/80 |
| Vitest tests passed | 2755/2755 |
| Node.js regression suite | Pass |
| Strict TypeScript type checking | Pass |
| Test TypeScript type checking | Pass |
| Production build | Pass |
| Locked dependency installation | Pass |
| Final backend regression status | PASS |

The final automated frontend regression ran all 2,755 Vitest tests in 80 test files on 100% of machines and the Node.js regression suite also passed. The application also successfully typechecked and built with TypeScript while maintaining the approved package lockfiles and without any dependency upgrades.

Manual browser testing was performed alongside automated validation, to validate user facing workflows through registered test accounts and services connected to the backend. These checks analyzed real application activities and not just simulated (frontend) responses.

The results provide a degree of functional correctness for the test environment and are not intended to provide formal browser certification or a complete cross browser compliance.


### 13.4 Database and API Validation

Reliable communication between application components of the DeepProof and integrity of the stored records was guaranteed by means of database and API validation. There are two SQLite databases: the application database that stores account data, trusted-circle membership, requests for data and cryptographic evidence, as well as the Cardano receipt database for storing receipts, transaction state and recovery information.

API testing was centered around authentication, authorization, request and response validation, backend-controlled lifecycle transitions, and error handling and enforcement. Database validation considered the consistency of transactions, preservation of historical evidence and prevention of duplicated or inconsistent records.

**Table 13.10 Database and API validation coverage**


| Testing area | Validation performed |
| --- | --- |
| API authentication | Assured access to protected endpoints. |
| API authorization | Unauthorized access to requests, circle records and receipts prevented. |
| Request validation | Failure or refusal to accept inputs that are not complete, were malformed or inconsistent. |
| Response validation | API Response structure & required fields verification. |
| Database Integrity | SQLite integrity checks over both application databases. |
| Transaction consistency | Reliability of accepted evidence and policy decisions across time. |
| Duplicate prevention | Prevention of duplicate decision acceptance and receipt registration. |
| Historical evidence | Preservation of signatures, timestamps and historical trust references. |
| Receipt persistence | Consistency of receipt identifiers, commitments and transaction records. |
| Recovery state | Commitment to maintain durable submission intents and recovery information. |

The audit of the databases before the live integration was complete and verified that the databases were consistent in receiving the receipts, while also checking the databases for integrity. No unresolved submission intents were found, and all ten confirmed Cardano receipts had unique transaction hashes.

**Table 13.11 Final Database validation results**


| Validation metric | Recorded result |
| --- | --- |
| Main application database integrity | Pass |
| Cardano receipt database integrity | Pass |
| Confirmed receipt records | 10 |
| Unique transaction hashes | 10 |
| Completed application recovery records | 10 |
| Unresolved submission intents | 0 |
| Unresolved wallet operation ownership | 0 |
| Overall database integrity | PASS |

The results show the same persistence and successful receipt's registration within the tested integration environment. The separation of Application-Level verification records from the blockchain transaction record also enables receipt registration and recovery without undoing an already persisted authoritative verification result.


### 13.5 Security and Cryptographic Testing

Security and cryptographic testing were also performed to assess DeepProof's capability to prevent unauthorized operations, to refuse invalid evidence and to guarantee the integrity of security sensitive records. Tests were conducted for account security, session management, device trust, digital signatures, cryptographic binding, historical evidence and receipt commitments.

Valid and invalid/incorrect data was used to test that valid operations were accepted and that invalid, tampered or unauthorized operations were rejected. Care was taken to distinguish between historical device trust and current device trust, such that when the device's trust changes subsequently, previously accepted historical evidence will not be invalidated.

**Table 13.12 Security and cryptographic validation**


| Testing area | Expected security behavior | Result |
| --- | --- | --- |
| Password security | Use Argon2id hashing to protect stored passwords. | Pass |
| Authentication | Deny access to invalid credentials and to protected requests that are not authenticated | Pass |
| Session invalidation | Revoke previous sessions on password change. | Pass |
| Access control | Prevent unauthorized access to protected resources. | Pass |
| Device ownership | Ignore inconsistent bindings of users and devices. | Pass |
| Device compromise | Revoke sessions of affected devices and block new trusted operations. | Pass |
| Digital signatures | Ignore evidence that is invalid or has been tampered with. | Pass |
| Request binding | Do not allow evidence to be used again for other questions or objections. | Pass |
| Replay and duplicate protection | Ensure that decisions are not accepted again and again. | Pass |
| Historical trust | Maintain historical acceptance evidence for changes of trust. | Pass |
| Receipt integrity | Identify changes to the content of a received message. | Pass |
| Private configuration isolation | Do not distribute private wallet information and runtime settings. | Pass |

#### Dependency Security Assessment

JavaScript dependency and Python dependency vulnerability assessments were done by running npm audit and OSV against the dependencies. Development dependencies were separated from production dependencies and implications for the potential impact of proposed remediation on compatibility were assessed.

A remediation trial with isolated dependency was performed. The non-compatible dependencies, however, were not included in the final release as it was not confirmed they were compatible with the validated cryptographic and blockchain integration.

**Table 13.13 Final dependency vulnerability assessment**


| Component | Low | Moderate | High | Critical |
| --- | --- | --- | --- | --- |
| Python dependencies – 30 packages | 0 | 0 | 0 | 0 |
| Frontend development dependencies | 1 | 0 | 0 | 0 |
| Frontend production dependencies | 0 | 0 | 0 | 0 |
| Cardano dependencies | 0 | 8 | 3 | 0 |

The frontend finding involved minimatch version 11.0.9. High-severity finding within the Cardano dependency tree involved @fastify/busboy 2,1,1, ip-address 9.0.5 and undici 5.29.0.

The isolated remediation trial resulted in a reduction of 11 Cardano and 1 front-end findings. However, approved dependency versions and package lockfiles were kept maintaining the validated system baseline.

These results are recorded as security issues that need to be explored and addressed prior to production deployment. The findings from a dependency audit may not reflect any vulnerabilities found in DeepProof that can be exploited independently.

#### Private Configuration and Credential Validation

To minimize exposure of sensitive operational information in the public repository, a local credential comparison was conducted. The validation checked credential-like test values and compared the value distribution's textual files with known private Cardano configuration values.

**Table 13.14 Credential and distribution security validation**


| Validation activity | Result |
| --- | --- |
| Credential like test locations examined | 44 |
| Test files compared against known private Cardano values | 886 |
| Matching private Cardano credentials detected | 0 |
| Original application distribution files verified using SHA-256 | 893 |
| Actual wallet credentials included | No |
| Private witness keys included | No |
| Live database included | No |
| Approved dependency lockfiles modified | No |

No matches were found for the known configuration values of the private Cardano. The development team also said that test-account passwords were different from personal account passwords but didn't independently confirm that passwords were not reused.

The security validation results confirm the security behavior of the tested prototype, but cannot replace a complete penetration test, formal cryptographic security certification or production readiness guarantee.


### 13.6 Policy and Eligibility Testing

To ensure that DeepProof processes verification requests in accordance with the applicable trusted-circle policy, and only receives responses from eligible participants, policy and eligibility testing was performed. The backend retains the authority over issues such as eligibility, request expiry, evidence acceptance and calculation of outcome.

Testing included member status, device trust, credential validity, roles of the participant, corroboration thresholds and restrictions on the request lifecycle. Special focus was placed on how to make corroboration supportive instead of confirming authorization from the expected sender.

Two different eligible corroborators were provided by this policy configuration for the integration testing, a waiting period of five minutes and an integration request expiry time of ten minutes, with early corroboration turned on.

**Table 13.15 Policy and eligible validation**


| Test scenario | Expected behavior | Result |
| --- | --- | --- |
| Active circle membership | Allow qualified members to join. | Pass |
| Invalid membership | Refuse ineligible participation. | Pass |
| Untrusted or compromised | Block the reception of new trusted responses. | Pass |
| Invalid corroboration credential | Refuse corroboration submission. | Pass |
| Requester or expected sender attempts corroboration | Eliminate both from being corroborator. | Pass |
| Duplicate corroboration | Avoid reacceptance and threshold inflation. | Pass |
| Duplicate corroboration | Allow activation within the coverage of the policy. | Pass |
| Early corroboration | Don't accept late work. | Pass |
| Expired request | Use authoritative sender confirmation. | Pass |
| Direct confirmation | Use authoritative sender rejection. | Pass |
| Direct rejection | Provide a validated, but not officially approved, result at the end of the term of validity (as per policy). | Pass |
| Sufficient eligible supporting responses | Create an unconfirmed result. | Pass |
| Insufficient supporting responses | Block a positive corroboration-based outcome (CONCERN_BLOCKS). | Pass |
| Accepted concern | Review requests according to their policy snapshot recorded. | Pass |
| Policy version preservation | Allow qualified members to join. | Pass |


#### Outcome Validation

The four outcomes of the authoritative verification were exercised in the live integration tests, including where there is insufficient corroboration and conflicting evidence. Decisions by the direct sender superseded corroboration, and corroboration-based decisions were non-final until the expiration of the request.

**Table 13.16 Policy-controlled outcome validation**


| Testing scenario | Recorded outcome | Result |
| --- | --- | --- |
| Expected sender confirms request | Directly Authorized | Pass |
| Expected sender rejects request | Reject | Pass |
| Two eligible supporting responses without concerns at expiry | Not Directly Authorized | Pass |
| Insufficient supporting responses at expiry  | Unverified | Pass |
| Accepted concern without a direct decision at expiry | Unverified | Pass |
| Expiry without accepted responses | Unverified | Pass |
| Permitted requester cancellation | Cancelled – no final verification receipt | Pass |

The results showed the system was able to preserve the distinction between direct authorization, supporting evidence and unresolved verification. Policy enforcement also ensured supporting responses wouldn't override an accepted concern in determining a corroboration-based outcome.

### 13.7 Genuine Midnight Proof Testing

The cryptographic verification mechanisms employed in DeepProof's corroboration workflow were genuine Midnight proof tested. Testing was done with Integrated application and real user accounts and the true proof runtime operating system from the Linux/WSL environment.

The goal was to make sure that corroboration evidence would only be accepted if it was successfully cryptographically verified and if the relevant conditions of the backend policy were met. The test also determined if the "Midnight" evidence could be independently verified after a series of changes to device trust.

DeepProof is a tool that does not assume the policy-controlled acceptance of evidence, but separates the verification of cryptographic proof from the acceptance of evidence. Therefore, a valid Midnight proof is not enough to ensure that the response will be accepted. Back-end requirements for membership status, device trust, the validity of credentials, request timing and proof-context binding must also be met.

**Table 13.17 Genuine Midnight proof validation results**


| Test scenario | Observed result | Status |
| --- | --- | --- |
| Proof-generation worker integrity | The integrity pin matched with the one calculated using the SHA-256 hash. | Pass |
| Native verifier integrity | An executable hash matched the integrity pin. | Pass |
| Genuine proof generation | Evidence produced in the course of corroboration of the actual account. | Pass |
| Independent proof verification | Successfully generated proof is performed. | Pass |
| Supporting response verification | Accepting evidence of “Midnight” that is verified. | Pass |
| Concern response verification | The evidence of the verified Midnight has been accepted as a concern. | Pass |
| Historical proof verification | Midnight evidence was formerly accepted and was still verifiable based on receipt examination. | Pass |
| Historical verification following device compromise | Owner exclusive rights acknowledged without reading main material. | Pass |
| Witness key protection | The integrity pin matched with the one calculated using the SHA-256 hash. | Pass |

The runtime integrity checks and live integration results were recorded, and true Midnight proof generation, verification and historical evidence examination were confirmed. Pasted

These results illustrate the use of real cryptographic proof verification in DeepProof as opposed to simulated corroboration results. Midnight activities took place off-chain in the validated Linux/WSL environment. This validation did not cover the mainnet deployment of midnight, nor independent reproduction of the runtimes on the clean machines.

### 13.8 Cardano and Receipt Verification Testing

The integration testing of Cardano was performed to ensure the following functions: receipt commitment generation, blockchain registration, transaction confirmation and independent receipt verification. The tests were carried out on Cardano's Preprod test network, and in the integrated application with real accounts with authentication.

The validation process looked at whether the commitments received were properly registered, stored and independently checked with blockchain metadata. It also evaluated if the initial verification result was separate from the status of the device on the blockchain and the current trust of the device.

In Cardano transaction metadata, only the cryptographic receipt commitment and the related version info were registered. The contents of the receipts were not stored on-chain, nor was the evidence of their receipt.

**Table 13.18 Cardano Integration and Receipt Validation Results**


| Test area | Validation performed | Status |
| --- | --- | --- |
| Receipt generation | Generation of receipts that can be moved after the finalisation of a request for an authoritative response. | Pass |
| Commitment generation | Deterministic SHA-256 commitment with data from canonical receipts and a random salt. | Pass |
| Blockchain generation | The receipt of commitments for the registration. | Pass |
| Transaction confirmed | The Cardano integration is used to confirm registered transactions. | Pass |
| Metadata verification | Ensuring receipt pledges are matched with transaction metadata label 2026. | Pass |
| Receipt download | Portable JSON receipts retrieval & download. | Pass |
| Historical evidence | Recalculation and comparison of the receipt commitments with on-chain values. | Pass |
| Outcome preservation | Re-verification of previously accepted evidence after compromise of the device. | Pass |
| Cardano automated testing | Outcome preservation: Separation of the authoritative verification outcomes from the status of the blockchain. | 26 Pass |
| TypeScript and build validation | Running of 26 Cardano unit tests. | Pass |

**Table 13.19 Independent Receipt Verification Checks**


| Verification check | Purpose |
| --- | --- |
| Signature validity | Checks if useable digital signature(s) are valid. |
| Request binding | Verifies that evidence is suitable for the request and challenge. |
| Device trust at signing | Checks history device trust for evidence signing. |
| Current device trust | Assesses the validity of the trust in the present state rather than one's historical perspectives. |
| Cardano commitment validity | Compares the receipt commitment calculated from the blockchain metadata. |
| Historical acceptance | Verifies that the backend, that is authoritative, accepted the evidence. |
| Outcome consistency | Establishes reliability of accepted evidence, policy and recorded outcome. |


### 13.9 Failure, Recovery and Concurrent Submission Testing

To test the reliability of DeepProof upon failure of verification operations, or recovery, if at any point a verification operation encounters invalid submission, service failure, interrupted processing or overlapping requests, failure, recovery and simultaneous submission testing were performed.

The main goal was to guarantee that failures would not have an impact on the authoritative verification results, historic evidence or receipt integrity. Special attention was paid to the prevention of the acceptance of duplicate evidence, finalisation of evidence, and the registration of duplicate blockchains.

The system uses transaction boundaries, durable submission records, controlled proof-generation concurrency and receipt recovery mechanisms to ensure consistency throughout the application and Cardano services.


| Test scenario | Expected system behavior | Validation result |
| --- | --- | --- |
| Duplicate decision submission | Avoid re-accepting the same decision. | Automated regression passed |
| Concurrent finalization | Avoid creation of duplicate authoritative finalization records. | Automated regression passed |
| Expired challenge submission | Don't accept entries outside of the allowable verification time. | Automated and integration testing passed |
| Invalid or Unavailable Midnight proof | Do not allow invalid proof verification to constitute a valid proof. | Automated regression passed |
| Concurrent Cardano wallet operations | Limit overlapping wallet operations using long-lasting ownership restrictions. | Observed during integration |
| Duplicate receipt registration | Avoid double registration of the same receipt in the blockchain. | Integration audit passed |
| Pending receipt registration | Keep the receipt and grant eligible registration recovery. | Live recovery passed |
| Interrupted wallet operation | Maintain ownership and submission records until safe recon. | Recovery mechanism implemented |
| Uncertain frontend submission response | Compare interface to authoritative backend state before allowing additional actions. | Automated regression passed  |
| Device compromise after evidence acceptance | Maintain historical evidence and implement current device restrictions. | Live integration passed |

During integration testing, a pending receipt registration encountered the WALLET_REGISTRATION_BUSY condition. There was no ability to continue to build transactions, and a wallet operation needed to be investigated. This proved the need for long-lasting ownership control to avoid conflicting operations on the blockchain. Pasted text(20261210-091552).txt

The recovery process was designed to maintain existing submitted records and to prevent re-transactioning of unsafe transactions. Any reconciliations that were interrupted (due to additional necessary reconciliations) were not automatically deemed released wallet ownership based on elapsed time, but were included for authorized operator review.

**Table 13.21 Final Recovery and Consistency Audit**


| Validation metric | Recorded result |
| --- | --- |
| Confirmed Cardano receipts | 10 |
| Unique transaction hashes | 10 |
| Completed receipt recovery records | 10 |
| Unresolved submission intents | 0 |
| Unresolved wallet operation ownership | 0 |
| Application database integrity | Pass |
| Cardano database integrity | Pass |


### 13.10 Deployment and End-to-end Integration Testing

For deployment and end-to-end integration testing, the operation of DeepProof was validated as a whole system instead of individual components. The tests were conducted in a controlled Windows and Linux/WSL environment using authentic accounts, real Midnight cryptographic proof operations and Cardano Preprod transactions.

The integrated environment was made up of four interdependent services. For each service, the availability, communication and associated responsibilities were verified within the full verification process.

**Table 13.22 Integrated Service Deployment Validation**


| Service | Port | Validation performed | Result |
| --- | --- | --- | --- |
| React frontend | 5173 | Interface rendering<br>Navigation and backend communication | Pass |
| FastAPI backend | 8000 | Authentication<br>API operations<br>Policy enforcement and persistence | Pass |
| Midnight proof server | 6300 | Genuine cryptographic proof generation<br>Integration with independent verification | Pass |
| Cardano receipt service | 3001 | Receipt registration<br>Transaction confirmed<br>Commitment verification | Pass |

All four local ports were accessible during final distribution validation with service connectivity checks. The services underwent functional testing to ensure that they were able to perform the desired verification workflows.

**Table 13.23 End-to-end Workflow Validation**


| Workflow | Validated behavior | Result |
| --- | --- | --- |
| Account registration and authentication | Account creation<br>Login<br>Authenticated session establishment | Pass |
| Circle onboarding | Invitation-based membership<br>Administrator approval | Pass |
| Device registration | Separate device approval<br>Trust establishment | Pass |
| Request creation | Creation and delivery of request to eligible recipients | Pass |
| Direct sender verification | Authoritative confirmation and rejection | Pass |
| Corroboration | Genuine Midnight proof generation <br>Independent verification | Pass |
| Policy evaluation | Threshold enforcement<br>Concern blocking<br>Expiry handling | Pass |
| Request cancellation | Authoritative cancellation without final receipt generation | Pass |
| Receipt registration | Successful Cardano Prepod commitment registration | Pass |
| Independent receipt verification | Validation of receipt integrity and historical evidence | Pass |
| Device compromise | Session invalidation<br>Preservation of historical evidence | Pass |
| Account management | Profile updates<br>Password changes <br>Session invalidation | Pass |


An application source with validated results was then made ready for publishing via the DeepProof GitHub repository, using the branch integration/final-system. Development history and contributing branches kept. Other wallet credentials, witness keys, service authentication secrets and live databases were not distributed publicly.

The deployment guide, integration status and security audit records are supporting documents for reproducing the validated environment. But the readiness for independent deployment of clean-machines and infrastructure readiness for production is not certified.

The end-to-end validation results show that DeepProof can be considered as an integrated functional hackathon prototype in the tested deployment environment.

### 13.11 Requirements Traceability and Final Validation Results

**Table 13.24 Requirements Traceability Matrix**


| ID | Requirement | Validation references | Final status |
| --- | --- | --- | --- |
| RT-01 | Secure account registration<br>Secure Authentication | Sections 13.3, 13.5 | Validated |
| RT-02 | Circle creation<br>Invitation-based onboarding | Sections 13.4, 13.10 | Validated |
| RT-03 | Membership approval<br>Device approval | Sections 13.5, 13.10 | Validated |
| RT-04 | Device trust<br>Compromise management | Sections 13.5, 13.9 | Validated |
| RT-05 | Request creation <br>Secure challenge binding | Sections 13.4, 13.5 | Validated |
| RT-06 | Direct sender confirmation<br>Direct sender rejection | Sections 13.6, 13.10 | Validated |
| RT-07 | Trusted-circle corroboration | Sections 13.6, 13.7 | Validated |
| RT-08 | Policy thresholds<br>Timing<br>Expiry enforcement | Sections 13.6 | Validated |
| RT-09 | Concern-blocking policy enforcement | Sections 13.6 | Validated |
| RT-10 | Authoritative verification outcomes | Sections 13.6, 13.8 | Validated |
| RT-11 | Secure cancellation | Sections 13.4, 13.10 | Validated |
| RT-12 | Genuine Midnight proof generation<br>Genuine Midnight proof verification | Sections 13.7 | Validated |
| RT-13 | Cardano receipt download<br>Cardano receipt independent verification | Sections 13.8 | Validated |
| RT-14 | Portable receipt download<br>Portable receipt independent verification | Sections 13.8 | Validated on Prepod |
| RT-15 | Historical evidence<br>Trust preservation | Sections 13.5, 13.8 | Validated |
| RT-16 | Duplicate submission prevention<br>Duplicate submission recovery | Sections 13.9 | Validated |
| RT-17 | Profile management<br>Password management | Sections 13.10 | Validated |
| RT-18 | Integrated service deployment | Sections 13.10 | Validated locally |

**Table 13.25 Final Consolidated Validation Results**


| Validation category | Final recorded result |
| --- | --- |
| Backend automated testing | 8881 successful test execution |
| React automated testing | 2755 tests passed |
| Frontend Node.js regression | Passed |
| Cardano automated testing | 26 tests passed |
| Frontend TypeScript validation | Passed |
| Frontend production build | Passed |
| Cardano TypeScript and build validation | Passed |
| Midnight runtime integrity | Passed |
| Confirmed Cardano receipts | 10 |
| Completed receipt recovery records | 10 |
| Unresolved submission intents | 0 |
| Unresolved wallet operation ownership | 0 |
| Database integrity | Passed |
| Integrated service availability | 4/4 services reachable |
| Final distribution integrity | Passed |

### Running Automated Tests

Run each component’s commands from the repository root in a separate terminal, with its dependencies installed. Use isolated test configuration rather than live application databases.

Backend:

```bash
python -m pytest
```

Frontend:

```bash
cd frontend
npm test
npm run typecheck:test
npm run build
```

Cardano service:

```bash
cd cardano
npm run check
```

Some integration tests require additional runtime provisioning
or environment configuration.

---

## Security Audit and Limitations

DeepProof is an integrated hackathon prototype and is not
represented as a production-certified financial or identity
verification service.

The final security review included dependency vulnerability
assessment, credential exclusion checks and submission integrity
verification.

### Dependency Audit

The recorded final dependency assessment identified:

| Dependency Area | Recorded Findings |
| --- | --- |
| Installed Python packages | No known vulnerabilities returned by the recorded OSV assessment |
| Frontend development dependencies | 1 low-severity finding |
| Frontend production dependencies | No reported findings |
| Cardano dependencies | 8 moderate and 3 high-severity findings |

The validated dependency versions and lockfiles were preserved
to avoid introducing unverified compatibility changes into the
final integrated system.

The remaining dependency findings are documented and require
further remediation and compatibility testing before production
deployment.

### Current Limitations

- The blockchain integration uses Cardano Preprod rather than mainnet.
- Genuine Midnight operation requires a compatible provisioned runtime.
- Secure wallet and witness configuration must be supplied separately.
- Clean-machine deployment has not been independently certified.
- Password recovery is deferred.
- Some extended trusted-circle lifecycle features remain outside
  the completed implementation scope.
- Production-scale performance, availability and penetration
  testing remain future work.
- DeepProof verifies request-related evidence rather than detecting
  every possible form of AI-generated media or impersonation.

See the [Final Security Audit](docs/FINAL_SECURITY_AUDIT.md)
for further information.

---

## Demo Video

The demonstration video is pending recording and publication. An unlisted YouTube link will be added once available.

---

## Documentation

| Document | Description |
| --- | --- |
| [Documentation Index](docs/INDEX.md) | Navigation to project and integration documentation. |
| [Final Integration Status](docs/FINAL_INTEGRATION_STATUS.md) | Final implementation and validation status. |
| [Deployment Guide](docs/DEPLOYMENT_GUIDE.md) | Runtime requirements and deployment instructions. |
| [Final Security Audit](docs/FINAL_SECURITY_AUDIT.md) | Dependency findings, credential checks and security limitations. |
| [Frontend Documentation](frontend/README.md) | Frontend setup and development information. |
| [Cardano Service Documentation](cardano/README.md) | Blockchain receipt service configuration and operation. |

### Submission Deliverables

| Deliverable | Status |
| --- | --- |
| Integrated application source code | Published |
| Frontend implementation | Included |
| Backend implementation | Included |
| Midnight integration | Included |
| Cardano integration | Included |
| Automated validation tests | Included |
| Integration documentation | Included |
| Security audit documentation | Included |
| Final technical report | Pending publication |
| Demonstration video | Pending publication |
| Official release tag | Pending final submission completion |

The final technical report and demonstration video will be
added following their completion.

---

## Repository Branches

The repository retains historical development branches to
provide a transparent record of the project lifecycle.

| Branch | Purpose |
| --- | --- |
| `main` | Official final submission branch following final PR approval and merge. |
| `integration/final-system` | Validated complete system integration prepared for submission. |
| `develop` | Historical collaborative development branch. |
| `integration/final-backend` | Historical backend consolidation and integration. |
| `integration/final-frontend` | Historical frontend consolidation and integration. |
| `feature/*` | Individual component development and contribution history. |
| `docs/apache-license` | Original Apache 2.0 licence contribution. |

Historical branches may contain earlier implementations,
superseded interfaces or incomplete integration states.

They are retained for contribution attribution, traceability
and development history, not as alternative final application
versions.

The final integrated system should be used as the authoritative
implementation for assessment.

---

## Team and Contributions

### Team ByteBunch

DeepProof was developed collaboratively for UniHack 2026.

The project combines contributions across:

- Application foundation and identity management.
- Request management and frontend development.
- Cryptographic decision verification.
- Trusted-circle corroboration.
- Policy evaluation and verification receipts.
- Midnight and Cardano integration.
- Final system integration and validation.
- Technical documentation and security assessment.

Individual contributions are documented through the repository's
commit history, development branches and pull requests.

- [Repository Contributors](https://github.com/CoinCeylon/DeepProof/graphs/contributors)
- [Pull Requests](https://github.com/CoinCeylon/DeepProof/pulls)
- [Development Branches](https://github.com/CoinCeylon/DeepProof/branches)

The Apache 2.0 licence contribution is preserved from
[Pull Request #16](https://github.com/CoinCeylon/DeepProof/pull/16).

---

## References supplied with the technical contribution

- ByteBunch. (2026). DeepProof [Computer software]. GitHub. https://github.com/CoinCeylon/DeepProof
- FastAPI. (n.d.). FastAPI. https://fastapi.tiangolo.com/

---

## License

DeepProof is licensed under the Apache License, Version 2.0.

See the [LICENSE](LICENSE) file for the full licence terms.

Third-party dependencies remain subject to their respective
licences and applicable terms.

---

<div align="center">

<img src="frontend/src/assets/branding/deepproof-logo.png" alt="DeepProof" width="180"/>

### Verify the request, not just the message.

**DeepProof | Team ByteBunch From Edith Cowan University | UniHack 2026**

Built to strengthen trust in an increasingly synthetic digital world.

</div>
