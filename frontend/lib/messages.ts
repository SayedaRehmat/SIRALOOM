export type CatalogLanguage = "en" | "ar";


/**
 * SIRALOOM application message catalog.
 *
 * Message IDs are stable semantic identifiers. Scientific data, identifiers,
 * API payloads, evidence text, and user-entered clinical content are never
 * passed through this catalog automatically.
 */
export type TranslationKey =
  | "app.workspace"
  | "app.governance"
  | "nav.dashboard"
  | "nav.operations"
  | "nav.cases"
  | "nav.variantWorkspace"
  | "nav.reviewQueue"
  | "nav.reports"
  | "nav.audit"
  | "nav.settings"
  | "nav.resources"
  | "nav.signOut"
  | "nav.signOutFailed"
  | "language.label"
  | "language.english"
  | "language.arabic"
  | "language.bilingual"
  | "session.checking"
  | "session.unavailable"
  | "session.retry"
  | "development.notice"
  | "dashboard.eyebrow"
  | "dashboard.title"
  | "dashboard.lead"
  | "dashboard.operationalView"
  | "dashboard.totalCases"
  | "dashboard.totalCasesHint"
  | "dashboard.activeAnalyses"
  | "dashboard.activeAnalysesHint"
  | "dashboard.needsAttention"
  | "dashboard.needsAttentionHint"
  | "dashboard.unreadNotifications"
  | "dashboard.unreadNotificationsHint"
  | "dashboard.worklist"
  | "dashboard.recentCases"
  | "dashboard.recentCasesHint"
  | "dashboard.viewAllCases"
  | "dashboard.lastUpdated"
  | "dashboard.createCase"
  | "dashboard.attention"
  | "dashboard.notifications"
  | "dashboard.unread"
  | "dashboard.noNotifications"
  | "dashboard.openNotification"
  | "dashboard.markRead"
  | "dashboard.notificationsPreviewLimit"
  | "dashboard.infrastructure"
  | "dashboard.capacityUnavailable"
  | "dashboard.capacityUnavailableHint"
  | "dashboard.storageNotWritable"
  | "dashboard.caseDataUnavailable"
  | "dashboard.notificationDataUnavailable"
  | "dashboard.actionFailed"
  | "dashboard.cases.title"
  | "dashboard.cases.body"
  | "dashboard.cases.link"
  | "dashboard.variant.title"
  | "dashboard.variant.body"
  | "dashboard.variant.link"
  | "dashboard.review.title"
  | "dashboard.review.body"
  | "dashboard.review.link"
  | "settings.eyebrow"
  | "settings.title"
  | "settings.lead"
  | "settings.identity"
  | "settings.currentSession"
  | "settings.email"
  | "settings.role"
  | "settings.userId"
  | "settings.organization"
  | "settings.entitlement"
  | "settings.loadingSession"
  | "settings.service"
  | "settings.backendConnection"
  | "settings.api"
  | "settings.health"
  | "settings.serverControlled"
  | "settings.activeContext"
  | "settings.browserContext"
  | "settings.caseId"
  | "settings.analysisId"
  | "settings.contextNote"
  | "settings.unableToLoad"
  | "resources.eyebrow"
  | "resources.title"
  | "resources.lead"
  | "resources.refresh"
  | "resources.catalog"
  | "resources.register"
  | "resources.registerHelp"
  | "resources.name"
  | "resources.provider"
  | "resources.type"
  | "resources.version"
  | "resources.build"
  | "resources.accessMethod"
  | "resources.location"
  | "resources.checksum"
  | "resources.license"
  | "resources.populationDefinition"
  | "resources.metadata"
  | "resources.registerCandidate"
  | "resources.pendingApprovals"
  | "resources.noResources"
  | "resources.noApprovals"
  | "resources.status"
  | "resources.actions"
  | "resources.qualify"
  | "resources.requestApproval"
  | "resources.qualificationVersion"
  | "resources.activate"
  | "resources.approve"
  | "resources.reject"
  | "resources.defer"
  | "resources.reason"
  | "resources.reasonRequired"
  | "resources.metadataInvalid"
  | "resources.registered"
  | "resources.qualificationResult"
  | "resources.qualificationBlocked"
  | "resources.approvalRequested"
  | "resources.approvalDecided"
  | "resources.activated"
  | "resources.apiUnavailable"
  | "resources.lifecycleNote"
  | "resources.stagingGap"
  | "resources.profiles"
  | "resources.profileHelp"
  | "resources.requiredCapabilities"
  | "resources.accessPolicy"
  | "resources.candidateOnly"
  | "resources.organization"
  | "resources.sourceExecutionMetadata"
  | "resources.sourceExecutionHelp"
  | "resources.loadError"
  | "resources.operationFailed"
  | "resources.providerFailures"
  | "resources.providerFailureRecords"
  | "resources.providerFailuresHelp"
  | "resources.loadingProviderFailures"
  | "resources.providerFailuresLoadError"
  | "resources.noProviderFailures"
  | "resources.failureType"
  | "resources.failureTime"
  | "resources.auditHash"
  | "workspace.gateRequired"
  | "workspace.resolveGate"
  | "workspace.gateDecision"
  | "workspace.gateAccept"
  | "workspace.gateOverride"
  | "workspace.gateMoreEvidence"
  | "workspace.gateRetry"
  | "workspace.gateReason"
  | "workspace.gateInputsChanged"
  | "workspace.gateSubmit"
  | "workspace.gateResolved"
  | "workspace.gateRetryNeedsChange"
  | "workspace.analysisProfile"
  | "workspace.toolchainProfile"
  | "workspace.toolchainUnavailable"
  | "workspace.toolchainDefault"
  | "workspace.assayProfile"
  | "workspace.noClinicalAssay"
  | "workspace.assayQcGateNotice"
  | "workspace.preflightTitle"
  | "workspace.preflightBlocked"
  | "workspace.preflightReady"
  | "workspace.preflightDetails"
  | "workspace.preflightIssues"
  | "workspace.preflightNoIssues"
  | "workspace.profileWes38"
  | "workspace.profileWgs38"
  | "workspace.profileWes37"
  | "workspace.files"
  | "workspace.filesLead"
  | "workspace.refreshFiles"
  | "workspace.noFiles"
  | "workspace.downloadArtifact"
  | "workspace.size"
  | "workspace.sha256"
  | "workspace.validationStatus"
  | "workspace.createdAt"
  | "resources.stagingReady"
  | "resources.stageRelease"
  | "resources.globalDiscovery"
  | "resources.globalDiscoveryDetails"
  | "resources.globalDiscoveryNotice"
  | "resources.prepareStaging"
  | "resources.executeStaging"
  | "resources.stagingRecords"
  | "resources.sourceUrl"
  | "resources.expectedSize"
  | "resources.expectedSha256"
  | "resources.storageAvailable"
  | "resources.storageRequired"
  | "resources.allowedHosts"
  | "resources.remoteStagingDisabled"
  | "resources.noStagingRecords"
  | "resources.stagingQueued"
  | "resources.stagingRunning"
  | "resources.stagingCompleted"
  | "resources.stagingBlocked"
  | "resources.stagingError"
  | "resources.resourceCacheRoot"
  | "resources.retryStaging"
  | "resources.stagingPolicy"
  | "resources.observedSize"
  | "resources.observedSha256"
  | "workspace.capacityPreflight"
  | "workspace.capacityEstimate"
  | "workspace.capacityNotConfigured"
  | "workspace.capacityReservationNotProvided"
  | "workspace.availableStorage"
  | "workspace.totalStorage"
  | "workspace.storageCapacityIssue"
  | "resources.storageCapacity"
  | "resources.uploadLimit"
  | "resources.capacityPreflightEnabled"
  | "resources.capacityPreflightDisabled"
  | "resources.totalStorage"
  | "resources.usedStorage"
  | "resources.freeStorage"
  | "resources.storageWritable"
  | "public.about"
  | "public.services"
  | "public.contact"
  | "public.signIn"
  | "public.startTrial"
  | "public.privacy"
  | "public.terms"
  | "public.brand.tagline"
  | "public.home.eyebrow"
  | "public.home.title"
  | "public.home.lead"
  | "public.home.traceable.title"
  | "public.home.platform.eyebrow"
  | "public.home.platform.title"
  | "public.home.platform.body"
  | "public.home.lifecycle.eyebrow"
  | "public.home.lifecycle.title"
  | "public.home.lifecycle.body"
  | "public.home.lifecycle.steps"
  | "public.home.product.eyebrow"
  | "public.home.product.title"
  | "public.home.product.body"
  | "public.home.traceable.body"
  | "public.home.review.title"
  | "public.home.review.body"
  | "public.home.extend.title"
  | "public.home.extend.body"
  | "public.about.eyebrow"
  | "public.about.title"
  | "public.about.lead"
  | "public.about.core.title"
  | "public.about.core.body"
  | "public.about.review.title"
  | "public.about.review.body"
  | "public.services.eyebrow"
  | "public.services.title"
  | "public.services.variant.eyebrow"
  | "public.services.variant.title"
  | "public.services.variant.body"
  | "public.services.variant.link"
  | "public.services.future"
  | "public.variant.eyebrow"
  | "public.variant.title"
  | "public.variant.lead"
  | "public.variant.case"
  | "public.variant.validate"
  | "public.variant.normalize"
  | "public.variant.evidence"
  | "public.variant.review"
  | "public.variant.report"
  | "public.variant.note"
  | "public.variant.create"
  | "public.contact.eyebrow"
  | "public.contact.title"
  | "public.contact.lead"
  | "public.contact.note"
  | "public.privacy.eyebrow"
  | "public.privacy.title"
  | "public.privacy.body"
  | "public.terms.eyebrow"
  | "public.terms.title"
  | "public.terms.body"
  | "public.pricing"
  | "public.platform.eyebrow"
  | "public.platform.title"
  | "public.platform.lead"
  | "public.platform.caseTitle"
  | "public.platform.caseBody"
  | "public.platform.workflowTitle"
  | "public.platform.workflowBody"
  | "public.platform.governanceTitle"
  | "public.platform.governanceBody"
  | "public.pricing.eyebrow"
  | "public.pricing.title"
  | "public.pricing.lead"
  | "public.pricing.trialTitle"
  | "public.pricing.trialBody"
  | "public.pricing.trialCta"
  | "public.pricing.labTitle"
  | "public.pricing.labBody"
  | "public.pricing.labCta"
  | "public.pricing.enterpriseTitle"
  | "public.pricing.enterpriseBody"
  | "public.pricing.enterpriseCta"
  | "public.pricing.note"
  | "auth.workspaceContext"
  | "auth.secure"
  | "auth.login.title"
  | "auth.signup.trialTitle"
  | "auth.signup.orgTitle"
  | "auth.login.body"
  | "auth.signup.trialBody"
  | "auth.signup.orgBody"
  | "auth.google"
  | "auth.or"
  | "auth.email"
  | "auth.password"
  | "auth.working"
  | "auth.signIn"
  | "auth.startTrial"
  | "auth.createAccount"
  | "auth.resetPassword"
  | "auth.newUser"
  | "auth.startFreeTrial"
  | "auth.haveAccount"
  | "auth.firebaseMissing"
  | "auth.failed"
  | "auth.invalidCredentials"
  | "auth.invalidEmail"
  | "auth.weakPassword"
  | "auth.accessRestricted"
  | "auth.sessionUnavailable"
  | "auth.enterEmail"
  | "auth.resetSent"
  | "auth.resetFailed"
  | "auth.googleFailed"
  | "auth.signOutFailed"
  | "auth.orgSwitch"
  | "nav.quality"
  | "nav.reanalysis"
  | "nav.pedigree"
  | "quality.kicker"
  | "quality.title"
  | "quality.lead"
  | "quality.gate"
  | "quality.noAssessment"
  | "quality.observations"
  | "quality.coverageImport"
  | "quality.coverageHelp"
  | "quality.minDepth"
  | "quality.coverageFile"
  | "quality.genesRecorded"
  | "quality.coverageGaps"
  | "quality.threshold"
  | "quality.noPanel"
  | "family.kicker"
  | "family.title"
  | "family.denovoHelp"
  | "family.pm3Help"
  | "family.proband"
  | "family.phenotype"
  | "family.parentageConfirmed"
  | "family.otherAllele"
  | "family.phaseConfirmed"
  | "family.addProband"
  | "family.recessive"
  | "family.calculate"
  | "family.points"
  | "family.notMet"
  | "family.use"
  | "quality.identity"
  | "quality.identityHelp"
  | "quality.maxTrioError"
  | "quality.runIdentity"
  | "quality.identityQueued"
  | "quality.sample"
  | "quality.recordedSex"
  | "quality.inferredSex"
  | "quality.xSites"
  | "quality.status"
  | "quality.noIdentity"
  | "quality.trio"
  | "quality.mendelianErrors"
  | "quality.genesWithCoverage"
  | "quality.meanDepth"
  | "quality.noGaps"
  | "quality.notReported"
  | "quality.reportNote"
  | "reanalysis.kicker"
  | "reanalysis.title"
  | "reanalysis.lead"
  | "reanalysis.trigger"
  | "reanalysis.reason"
  | "reanalysis.fromStep"
  | "reanalysis.status"
  | "reanalysis.created"
  | "reanalysis.execute"
  | "reanalysis.started"
  | "reanalysis.none"
  | "pedigree.kicker"
  | "pedigree.title"
  | "pedigree.lead"
  | "pedigree.noCase"
  | "pedigree.none"
  | "pedigree.legend"
  | "triage.runPrioritisation"
  | "triage.prioritisationQueued"
  | "triage.prioritisation"
  | "triage.noPrioritisation"
  | "triage.col.phenotype"
  | "triage.combined"
  | "triage.phenotypeScore"
  | "triage.panelOverride"
  | "nav.panels"
  | "panels.kicker"
  | "nav.specifications"
  | "specs.kicker"
  | "specs.title"
  | "specs.lead"
  | "specs.gene"
  | "specs.filter"
  | "specs.status"
  | "specs.configured"
  | "specs.laboratoryDefined"
  | "specs.criterionText"
  | "specs.sourceType"
  | "specs.fromSpecification"
  | "specs.fromPolicy"
  | "specs.quote"
  | "specs.policyReference"
  | "specs.reason"
  | "specs.save"
  | "specs.saved"
  | "specs.reapprove"
  | "specs.reapproveReason"
  | "specs.reapprovalRequired"
  | "specs.approved"
  | "specs.select"
  | "specs.none"
  | "panels.title"
  | "panels.lead"
  | "panels.importTitle"
  | "panels.source"
  | "panels.panelId"
  | "panels.version"
  | "panels.latest"
  | "panels.offlineFile"
  | "panels.import"
  | "panels.labTitle"
  | "panels.name"
  | "panels.genes"
  | "panels.create"
  | "panels.library"
  | "panels.greenGenes"
  | "panels.selected"
  | "panels.useForCase"
  | "nav.triage"
  | "triage.kicker"
  | "triage.title"
  | "triage.lead"
  | "triage.noAnalysis"
  | "triage.failed"
  | "triage.model"
  | "triage.model.ANY"
  | "triage.model.AUTOSOMAL_DOMINANT"
  | "triage.model.AUTOSOMAL_RECESSIVE"
  | "triage.model.X_LINKED"
  | "triage.panel"
  | "triage.maxAf"
  | "triage.maxAfDefault"
  | "triage.lowImpact"
  | "triage.run"
  | "triage.candidates"
  | "triage.analysed"
  | "triage.basis"
  | "triage.threshold"
  | "triage.col.tier"
  | "triage.col.gene"
  | "triage.col.variant"
  | "triage.col.consequence"
  | "triage.col.zygosity"
  | "triage.col.frequency"
  | "triage.col.clinvar"
  | "triage.col.classification"
  | "triage.col.reasons"
  | "triage.curate"
  | "review.pointsTitle"
  | "review.pointsTotal"
  | "review.pointsPathogenic"
  | "review.pointsBenign"
  | "review.pointsStandalone"
  | "review.pointsScale"
  | "review.ruleSet"
  | "review.ruleSetBaseline"
  | "auth.local.body"
  | "auth.local.help"
  | "auth.oidc.body"
  | "auth.oidc.signIn"
  | "setup.eyebrow"
  | "setup.title"
  | "setup.body"
  | "setup.organization"
  | "setup.displayName"
  | "setup.confirmPassword"
  | "setup.passwordPolicy"
  | "setup.passwordMismatch"
  | "setup.failed"
  | "setup.create"
  | "setup.completeTitle"
  | "setup.completeBody"
  | "invite.local.body"
  | "onboarding.secure"
  | "onboarding.trialEyebrow"
  | "onboarding.orgEyebrow"
  | "onboarding.trialTitle"
  | "onboarding.orgTitle"
  | "onboarding.trialBody"
  | "onboarding.orgBody"
  | "onboarding.labName"
  | "onboarding.optional"
  | "onboarding.verifyBody"
  | "onboarding.checking"
  | "onboarding.verified"
  | "onboarding.resend"
  | "onboarding.create"
  | "onboarding.createOrg"
  | "onboarding.creating"
  | "onboarding.signOut"
  | "onboarding.returnSignIn"
  | "onboarding.accessRequired"
  | "onboarding.signInFirst"
  | "onboarding.firebaseMissing"
  | "onboarding.verifySent"
  | "onboarding.verifyCheckFailed"
  | "onboarding.verifyFailed"
  | "onboarding.notVerified"
  | "onboarding.createFailed"
  | "invite.checking"
  | "invite.firebaseMissing"
  | "invite.unavailable"
  | "invite.eyebrow"
  | "invite.title"
  | "invite.description"
  | "invite.tokenMissing"
  | "invite.verifyRequired"
  | "invite.acceptFailed"
  | "invite.verificationSent"
  | "invite.resendFailed"
  | "invite.signIn"
  | "invite.resend"
  | "invite.accepting"
  | "invite.accept"
  | "invite.switchAccount"
  | "workflow.case"
  | "workflow.specimen"
  | "workflow.variantFile"
  | "workflow.index"
  | "workflow.review"
  | "workflow.inputValidation"
  | "workflow.normalization"
  | "workflow.annotation"
  | "workflow.population"
  | "workflow.evidence"
  | "workflow.acmg"
  | "workflow.humanReview"
  | "workflow.reportability"
  | "workflow.report"
  | "workflow.caseHistory"
  | "workflow.stageDetails"
  | "workspace.eyebrow"
  | "workspace.subtitle"
  | "workspace.title"
  | "workspace.lead"
  | "workspace.startCase"
  | "workspace.caseIdentifier"
  | "workspace.clinicalIndication"
  | "workspace.registerSpecimen"
  | "workspace.vcfIntake"
  | "workspace.selectSpecimen"
  | "workspace.vcfSpecimenOptional"
  | "workspace.inputPersisted"
  | "workspace.registerInput"
  | "workspace.startAnalysis"
  | "workspace.durableWorkflow"
  | "audit.analysesCount"
  | "dashboard.apiError"
  | "triage.dataVersion"
  | "audit.casesCount"
  | "audit.eventsCount"
  | "audit.casesLoadFailed"
  | "audit.historyLoadFailed"
  | "reports.signedSha"
  | "reports.finalizeFailed"
  | "caseAccess.read"
  | "caseAccess.write"
  | "caseAccess.review"
  | "caseAccess.reportsLoadFailed"
  | "caseAccess.loadFailed"
  | "caseAccess.updated"
  | "caseAccess.revoked"
  | "caseAccess.updateFailed"
  | "caseAccess.kicker"
  | "caseAccess.title"
  | "caseAccess.revoke"
  | "caseAccess.noMembers"
  | "resources.retire"
  | "resources.retired"
  | "resources.retireReasonPrompt"
  | "resources.stagingMax"
  | "resources.notBuildSpecific"
  | "resources.locationCachePlaceholder"
  | "resources.resourcesCount"
  | "resources.allStatuses"
  | "resources.allTypes"
  | "resources.noChecksum"
  | "resources.maxReleaseSize"
  | "resources.attempt"
  | "resources.pendingCount"
  | "resources.qualification"
  | "resources.supportedProfiles"
  | "resources.sizeRequired"
  | "resources.checksumRequired"
  | "resources.metadataObject"
  | "resources.resetTemplate"
  | "resources.working"
  | "resources.decisionPlaceholder"
  | "resources.profileId"
  | "resources.assay"
  | "settings.day"
  | "settings.days"
  | "settings.creating"
  | "settings.createInvitation"
  | "settings.invitationLinkNote"
  | "settings.checking"
  | "settings.memberRole"
  | "settings.memberStatus"
  | "settings.membersLoadFailed"
  | "settings.emailRequired"
  | "settings.invitationCreated"
  | "settings.invitationFailed"
  | "settings.membershipUpdated"
  | "settings.membershipFailed"
  | "settings.membersRefreshFailed"
  | "settings.orgAccess"
  | "settings.labMembers"
  | "settings.noMembers"
  | "settings.adminProtected"
  | "settings.inviteStaff"
  | "settings.expiresIn"
  | "settings.invitationLink"
  | "cases.invalidPrimaryShort"
  | "cases.continueToIndex"
  | "cases.callerReviewReason"
  | "cases.loadFailed"
  | "cases.created"
  | "cases.loaded"
  | "cases.createFailed"
  | "cases.specimenRequired"
  | "cases.specimenFailed"
  | "cases.uploadingIndex"
  | "cases.uploadingVcf"
  | "cases.uploadFailed"
  | "cases.specimenSelect"
  | "cases.notSupplied"
  | "review.rationaleRequired"
  | "review.proband"
  | "review.sampled"
  | "review.sex"
  | "review.parent"
  | "review.parentMember"
  | "review.childMember"
  | "review.currentVersion"
  | "review.noConfirmationRecord"
  | "review.due"
  | "review.consent"
  | "review.caseKicker"
  | "review.unspecifiedSource"
  | "review.governanceLoadFailed"
  | "review.pedigreeLoadFailed"
  | "review.startFailed"
  | "review.criterionFailed"
  | "review.reasonFirst"
  | "review.approvedVersioned"
  | "review.moreEvidenceRequested"
  | "review.actionFailed"
  | "review.memberFailed"
  | "review.relationshipFailed"
  | "review.segregationFailed"
  | "review.inheritanceFailed"
  | "review.phenotypeFailed"
  | "review.confirmationFailed"
  | "review.followUpFailed"
  | "review.secondaryFailed"
  | "review.s01"
  | "review.s02"
  | "review.s03"
  | "review.addMember"
  | "review.noGenotype"
  | "review.caseInheritanceContext"
  | "review.noCaseInheritance"
  | "review.s04"
  | "review.noData"
  | "review.s05"
  | "review.notAssigned"
  | "review.s05b"
  | "review.s06"
  | "review.noAutomatedRationale"
  | "review.s07"
  | "review.reportabilityDecision"
  | "review.s08"
  | "workspace.reanalysisQueued"
  | "workspace.criterionSaved"
  | "workspace.reportDraftGenerated"
  | "workspace.unread"
  | "workspace.analysisVersion"
  | "workspace.attempt"
  | "workspace.inputSize"
  | "workspace.estimatedForStep"
  | "workspace.resource"
  | "workspace.required"
  | "workspace.annotationCheckpoints"
  | "workspace.started"
  | "workspace.lastUpdate"
  | "workspace.searchingPubmed"
  | "workspace.searchPubmed"
  | "workspace.literatureNoMatch"
  | "workspace.citationCandidates"
  | "workspace.population"
  | "workspace.manualReassessmentRequired"
  | "workspace.reportTitle"
  | "workspace.chooseVcf"
  | "workspace.loadCase"
  | "workspace.createCase"
  | "workspace.reanalysisReason"
  | "workspace.reanalysisFailed"
  | "workspace.changeAwareFailed"
  | "workspace.reviewStartFailed"
  | "workspace.pubmedNoMatch"
  | "workspace.pubmedRetrieved"
  | "workspace.pubmedFailed"
  | "workspace.criterionReviewFailed"
  | "workspace.moreEvidenceFailed"
  | "workspace.approvalFailed"
  | "workspace.reportGenerationFailed"
  | "workspace.navClinicalContext"
  | "workspace.navPhenotypes"
  | "workspace.indicationPlaceholder"
  | "workspace.specimenId"
  | "workspace.referenceGenome"
  | "workspace.humanActionRequired"
  | "workspace.nextRequiredAction"
  | "workspace.openNextStep"
  | "workspace.literatureDiscovery"
  | "workspace.annotatedGene"
  | "workspace.noGeneSymbol"
  | "workspace.openPubmed"
  | "workspace.criterionReasonPlaceholder"
  | "workspace.approvalReasonPlaceholder"
  | "clinicalIntake.revision"
  | "clinicalIntake.noRevision"
  | "clinicalIntake.savedNotice"
  | "clinicalIntake.saving"
  | "clinicalIntake.saveDraft"
  | "clinicalIntake.refreshing"
  | "clinicalIntake.refresh"
  | "clinicalIntake.history"
  | "clinicalIntake.phenotypeReview"
  | "clinicalIntake.familyReview"
  | "clinicalIntake.recordedBy"
  | "clinicalIntake.loadFailed"
  | "clinicalIntake.saveFailed"
  | "clinicalIntake.kicker"
  | "clinicalIntake.title"
  | "clinicalIntake.referralContext"
  | "clinicalIntake.indication"
  | "clinicalIntake.indicationPlaceholder"
  | "clinicalIntake.question"
  | "clinicalIntake.questionPlaceholder"
  | "clinicalIntake.summary"
  | "clinicalIntake.summaryPlaceholder"
  | "clinicalIntake.ageSection"
  | "clinicalIntake.ageValue"
  | "clinicalIntake.agePlaceholder"
  | "clinicalIntake.ageUnit"
  | "clinicalIntake.ageAsOf"
  | "clinicalIntake.priorTesting"
  | "clinicalIntake.addPriorTest"
  | "clinicalIntake.testType"
  | "clinicalIntake.performedOn"
  | "clinicalIntake.laboratory"
  | "clinicalIntake.accession"
  | "clinicalIntake.resultStatus"
  | "clinicalIntake.artifactId"
  | "clinicalIntake.artifactPlaceholder"
  | "clinicalIntake.sourceReference"
  | "clinicalIntake.sourceReferencePlaceholder"
  | "clinicalIntake.resultSummary"
  | "clinicalIntake.resultSummaryPlaceholder"
  | "clinicalIntake.testPlaceholder"
  | "clinicalIntake.removeTest"
  | "clinicalIntake.noPriorTests"
  | "clinicalIntake.differentials"
  | "clinicalIntake.addDifferential"
  | "clinicalIntake.system"
  | "clinicalIntake.systemPlaceholder"
  | "clinicalIntake.code"
  | "clinicalIntake.display"
  | "clinicalIntake.certainty"
  | "clinicalIntake.clinicalStatus"
  | "clinicalIntake.removeDifferential"
  | "clinicalIntake.noDifferentials"
  | "clinicalIntake.attestations"
  | "clinicalIntake.phenotypeReviewStatus"
  | "clinicalIntake.familyReviewStatus"
  | "clinicalIntake.phenotypeNote"
  | "clinicalIntake.phenotypeNotePlaceholder"
  | "clinicalIntake.familyNote"
  | "clinicalIntake.familyNotePlaceholder"
  | "clinicalIntake.notApplicableReason"
  | "clinicalIntake.notApplicablePlaceholder"
  | "clinicalIntake.sourceDocs"
  | "clinicalIntake.sourceDocsPlaceholder"
  | "clinicalIntake.complete"
  | "clinicalIntake.markNotApplicable"
  | "clinicalIntake.noHistory"
  | "phenotypeIntake.ontology"
  | "phenotypeIntake.saved"
  | "phenotypeIntake.savedUnresolved"
  | "phenotypeIntake.familyMemberSubject"
  | "phenotypeIntake.saving"
  | "phenotypeIntake.save"
  | "phenotypeIntake.refreshing"
  | "phenotypeIntake.refresh"
  | "phenotypeIntake.recorded"
  | "phenotypeIntake.proband"
  | "phenotypeIntake.unresolvedTerm"
  | "phenotypeIntake.observedAtMissing"
  | "phenotypeIntake.onset"
  | "phenotypeIntake.severity"
  | "phenotypeIntake.severityTerm"
  | "phenotypeIntake.loadFailed"
  | "phenotypeIntake.saveFailed"
  | "phenotypeIntake.ageInvalid"
  | "phenotypeIntake.ageUnitUnsupported"
  | "phenotypeIntake.kicker"
  | "phenotypeIntake.title"
  | "phenotypeIntake.termSection"
  | "phenotypeIntake.termSearch"
  | "phenotypeIntake.termSearchPlaceholder"
  | "phenotypeIntake.hpoId"
  | "phenotypeIntake.termLabel"
  | "phenotypeIntake.termLabelPlaceholder"
  | "phenotypeIntake.subject"
  | "phenotypeIntake.subjectProband"
  | "phenotypeIntake.status"
  | "phenotypeIntake.observedAt"
  | "phenotypeIntake.searchResults"
  | "phenotypeIntake.ontologyUnavailable"
  | "phenotypeIntake.characterization"
  | "phenotypeIntake.onsetDescription"
  | "phenotypeIntake.onsetPlaceholder"
  | "phenotypeIntake.onsetAge"
  | "phenotypeIntake.onsetAgePlaceholder"
  | "phenotypeIntake.ageUnit"
  | "phenotypeIntake.resolutionAge"
  | "phenotypeIntake.resolutionAgePlaceholder"
  | "phenotypeIntake.resolutionAgeUnit"
  | "phenotypeIntake.severityWording"
  | "phenotypeIntake.severityPlaceholder"
  | "phenotypeIntake.severityHpo"
  | "phenotypeIntake.hpoOptional"
  | "phenotypeIntake.laterality"
  | "phenotypeIntake.temporal"
  | "phenotypeIntake.courseHpo"
  | "phenotypeIntake.courseHpoPlaceholder"
  | "phenotypeIntake.modifiers"
  | "phenotypeIntake.modifiersPlaceholder"
  | "phenotypeIntake.siteSection"
  | "phenotypeIntake.siteSystem"
  | "phenotypeIntake.siteSystemPlaceholder"
  | "phenotypeIntake.siteCode"
  | "phenotypeIntake.code"
  | "phenotypeIntake.siteDisplay"
  | "phenotypeIntake.siteDisplayPlaceholder"
  | "phenotypeIntake.episodes"
  | "phenotypeIntake.count"
  | "phenotypeIntake.periodValue"
  | "phenotypeIntake.period"
  | "phenotypeIntake.periodUnit"
  | "phenotypeIntake.provenance"
  | "phenotypeIntake.source"
  | "phenotypeIntake.reference"
  | "phenotypeIntake.referencePlaceholder"
  | "phenotypeIntake.note"
  | "phenotypeIntake.notePlaceholder"
  | "phenotypeIntake.clear"
  | "phenotypeIntake.loading"
  | "phenotypeIntake.none"
  | "phenotypeIntake.needsReview"
  | "phenotypeIntake.attributes"
  | "phenotypeIntake.evidence"
  | "cases.callerReviewRequired"
  | "cases.callerReviewExplain"
  | "cases.callerReviewAccept"
  | "cases.callerReviewSopPrompt"
  | "cases.callerReviewRecorded"
  | "workspace.cancelAnalysis"
  | "workspace.cancelReasonPrompt"
  | "workspace.cancelRequested"
  | "workspace.analysisCancelled"
  | "workspace.analysisCancelFailed"
  | "workspace.checkpointPersisted"
  | "workspace.analyzedVariants"
  | "workspace.waitingAnalysis"
  | "workspace.variantsWillPopulate"
  | "workspace.completeReport"
  | "workspace.allAnalyzedVariants"
  | "workspace.completeReportLead"
  | "workspace.downloadCsv"
  | "workspace.downloadJson"
  | "workspace.noCompleteDataset"
  | "workspace.completeDatasetPending"
  | "workspace.first100Note"
  | "workspace.variantEvidence"
  | "workspace.noVariantSelected"
  | "workspace.selectVariantAfterAnalysis"
  | "workspace.canonical"
  | "workspace.normalization"
  | "workspace.noEvidence"
  | "workspace.humanDecisionWorkspace"
  | "workspace.reviewPending"
  | "workspace.automatedOutputProposed"
  | "workspace.proposedCurrent"
  | "workspace.startReview"
  | "workspace.accept"
  | "workspace.reject"
  | "workspace.criterionReviewReason"
  | "workspace.finalApprovalReason"
  | "workspace.approveClassification"
  | "workspace.requestMoreEvidence"
  | "workspace.generateReport"
  | "workspace.noReviewActions"
  | "workspace.finalReport"
  | "workspace.noReportGenerated"
  | "workspace.reportPending"
  | "workspace.reportSignoutReason"
  | "workspace.reportSignoutReasonRequired"
  | "workspace.reportSignoutRoleHelp"
  | "workspace.reportSignoutRoleChecking"
  | "workspace.finalizeReport"
  | "workspace.downloadPdf"
  | "workspace.caseTimeline"
  | "workspace.auditReconstructable"
  | "workspace.noAuditEvents"
  | "workspace.exportHistory"
  | "workspace.export"
  | "workspace.status"
  | "workspace.downloadHistoryZip"
  | "workspace.ready"
  | "workspace.notSelected"
  | "workspace.created"
  | "workspace.new"
  | "workspace.loading"
  | "workspace.checkingBackend"
  | "workspace.backendConnected"
  | "workspace.reconnecting"
  | "workspace.reviewRevision"
  | "workspace.manualClassificationTitle"
  | "workspace.manualClassificationHelp"
  | "workspace.manualClassificationResult"
  | "workspace.manualClassificationEvidence"
  | "workspace.manualClassificationRationale"
  | "workspace.manualClassificationSubmit"
  | "workspace.manualClassificationSaved"
  | "workspace.manualClassificationEvidenceRequired"
  | "workspace.manualClassificationFailed"
  | "workspace.selectEvidence"
  | "workspace.classPathogenic"
  | "workspace.classLikelyPathogenic"
  | "workspace.classVus"
  | "workspace.classLikelyBenign"
  | "workspace.classBenign"
  | "workspace.noClassification"
  | "workspace.noAutomatedRationale"
  | "workspace.reportArtifact"
  | "workspace.queued"
  | "workspace.caseAndVcfFirst"
  | "workspace.errorLoadCase"
  | "workspace.errorCompleteReport"
  | "workspace.errorExportState"
  | "workspace.errorVariantDetails"
  | "workspace.caseCreated"
  | "workspace.caseLoaded"
  | "workspace.caseCreationFailed"
  | "workspace.caseSpecimenRequired"
  | "workspace.specimenRegistered"
  | "workspace.specimenRegistrationFailed"
  | "workspace.specimenRequired"
  | "workspace.vcfSampleName"
  | "workspace.sampleNameUnavailable"
  | "workspace.uploadFailed"
  | "workspace.downloadFailed"
  | "workspace.caseVcfRequired"
  | "workspace.analysisQueued"
  | "workspace.analysisStartFailed"
  | "workspace.reviewStarted"
  | "workspace.reviewReasonRequired"
  | "workspace.reasonRequired"
  | "workspace.moreEvidenceRequested"
  | "workspace.approvalReasonRequired"
  | "workspace.classificationApproved"
  | "workspace.reportFinalized"
  | "workspace.reportFinalizationFailed"
  | "workspace.reportRefreshFailed"
  | "workspace.exportQueued"
  | "workspace.exportFailed"
  | "workspace.backendReconnectingPrefix"
  | "workspace.connectionUnavailable"
  | "workspace.inputRegisteredPrefix"
  | "workspace.inputValidationFailedPrefix"
  | "workspace.downloadFailedPrefix"
  | "workspace.variantsCount"
  | "workspace.rowsCount"
  | "workspace.eventsCount"
  | "workspace.unknown"
  | "workspace.noData"
  | "workspace.evidence"
  | "workspace.unknownSource"
  | "workspace.unversioned"
  | "workspace.service"
  | "workspace.pipeline"
  | "workspace.caseSection"
  | "workspace.caseId"
  | "workspace.specimenSection"
  | "workspace.blood"
  | "workspace.saliva"
  | "workspace.buccal"
  | "workspace.other"
  | "workspace.inputSection"
  | "workspace.phaseOne"
  | "workspace.choose"
  | "workspace.artifactId"
  | "workspace.executionSection"
  | "workspace.interpretationSection"
  | "workspace.position"
  | "workspace.refAlt"
  | "workspace.build"
  | "workspace.review"
  | "workspace.selected"
  | "workspace.open"
  | "workspace.evidenceSection"
  | "workspace.reviewSection"
  | "workspace.decisionHistory"
  | "workspace.reportSection"
  | "workspace.auditSection"
  | "workspace.auditLead"
  | "workspace.footer"
  | "workspace.reanalysisTitle"
  | "workspace.reanalysisLead"
  | "workspace.reanalysisRequest"
  | "workspace.reanalysisNotification"
  | "workspace.reanalysisAffected"
  | "workspace.markRead"
  | "cases.eyebrow"
  | "cases.title"
  | "cases.lead"
  | "cases.back"
  | "cases.registry"
  | "cases.existing"
  | "cases.registryHelp"
  | "cases.none"
  | "cases.createHelp"
  | "cases.actionFailed"
  | "cases.info"
  | "cases.identifier"
  | "cases.indication"
  | "cases.create"
  | "cases.specimen"
  | "cases.specimenIdentifier"
  | "cases.specimenType"
  | "cases.vcfSampleName"
  | "cases.registered"
  | "cases.typeUnspecified"
  | "cases.upload"
  | "cases.reference"
  | "cases.index"
  | "cases.ready"
  | "cases.caseState"
  | "cases.readyAnalysis"
  | "cases.validationDiagnostics"
  | "cases.blood"
  | "cases.saliva"
  | "cases.buccal"
  | "cases.tissue"
  | "cases.other"
  | "cases.case"
  | "cases.specimenLabel"
  | "cases.build"
  | "cases.primaryValidation"
  | "cases.indexLabel"
  | "cases.validatedSuccessfully"
  | "cases.validationWarnings"
  | "cases.sourceOnlyFormatFields"
  | "cases.sourceOnlyFormatFieldsPolicy"
  | "cases.failedValidation"
  | "reports.eyebrow"
  | "reports.title"
  | "reports.lead"
  | "reports.analysisId"
  | "reports.type"
  | "reports.clinical"
  | "reports.analytical"
  | "reports.evaluate"
  | "reports.generate"
  | "reports.section"
  | "reports.none"
  | "reports.help"
  | "reports.human"
  | "reports.noSelected"
  | "reports.selectHelp"
  | "reports.variant"
  | "reports.disposition"
  | "reports.reviewVersion"
  | "reports.policy"
  | "reports.finalDisposition"
  | "reports.rationale"
  | "reports.finalize"
  | "reports.versions"
  | "reports.lineage"
  | "reports.noReports"
  | "reports.reportHelp"
  | "reports.pdf"
  | "reports.signout"
  | "reports.authorizationChecking"
  | "reports.authorizationUnavailable"
  | "reports.writeRoleHelp"
  | "reports.signoutRoleHelp"
  | "audit.eyebrow"
  | "audit.title"
  | "audit.lead"
  | "audit.open"
  | "audit.history"
  | "audit.refresh"
  | "audit.none"
  | "audit.help"
  | "audit.openCases"
  | "audit.timeline"
  | "audit.eventsNone"
  | "audit.selectHelp"
  | "review.eyebrow"
  | "review.title"
  | "review.lead"
  | "review.open"
  | "review.analysisId"
  | "review.status"
  | "review.classification"
  | "review.reportability"
  | "review.refresh"
  | "review.queue"
  | "review.none"
  | "review.refreshHelp"
  | "review.select"
  | "review.dossier"
  | "review.clinicalClassification"
  | "review.build"
  | "review.noIndication"
  | "review.hpo"
  | "review.hpoNone"
  | "review.present"
  | "review.phenotypeState"
  | "review.stateAbsent"
  | "review.stateExcluded"
  | "review.stateUnknown"
  | "review.stateNotAssessed"
  | "review.addingHpo"
  | "review.addHpo"
  | "review.phenotype"
  | "review.phenotypeMatchStatus"
  | "review.phenotypeMatchTerms"
  | "review.phenotypeMatchUnvalidated"
  | "review.phenotypeMatchNoTerms"
  | "review.hpoaAssertions"
  | "review.hpoaDisease"
  | "review.hpoaNot"
  | "review.hpoaReported"
  | "review.hpoaEvidence"
  | "review.hpoaFrequency"
  | "review.hpoaOnset"
  | "review.hpoaSex"
  | "review.hpoaReviewOnly"
  | "review.hpoaPatientComparison"
  | "review.hpoaPatientComparisonMethod"
  | "review.hpoaOntologyRelease"
  | "review.hpoaPresentVsNot"
  | "review.hpoaPresentVsZeroFrequency"
  | "review.hpoaPresentVsNotAndFrequency"
  | "review.hpoaPresentVsHpoExcluded"
  | "review.hpoaPresentVsZeroPercent"
  | "review.hpoaPresentVsZeroOfN"
  | "review.hpoaZeroFrequencyCaveat"
  | "review.hpoaAbsentVsReported"
  | "review.hpoaPatientTerm"
  | "review.hpoaSourceTerm"
  | "review.hpoaQualifier"
  | "review.hpoaComparisonReviewOnly"
  | "review.hpoaContradictoryPatientTerms"
  | "review.hpoaUnresolvedPatientTerms"
  | "review.hpoaUnresolvedSourceTerms"
  | "review.hpoaNonPhenotypicSkipped"
  | "review.provenance"
  | "review.resourceId"
  | "review.requestDigest"
  | "review.responseDigest"
  | "review.sourceRecord"
  | "review.geneDiseaseNone"
  | "review.inheritance"
  | "review.family"
  | "review.familyHelp"
  | "review.familyNone"
  | "review.parentChild"
  | "review.relationshipNone"
  | "review.addRelationship"
  | "review.segregation"
  | "review.segregationNone"
  | "review.familyMember"
  | "review.zygosity"
  | "review.phase"
  | "review.phenotypeStatus"
  | "review.recordObservation"
  | "review.inheritanceAssessment"
  | "review.inheritanceHelp"
  | "review.assessModels"
  | "review.noModel"
  | "review.context"
  | "review.variant"
  | "review.gene"
  | "review.transcriptSelection"
  | "review.transcriptConsequences"
  | "review.annotationOptions"
  | "review.annotationResponseHash"
  | "review.population"
  | "review.populationNone"
  | "review.qc"
  | "review.qcNone"
  | "review.assay"
  | "review.assayProfile"
  | "review.assayHelp"
  | "review.profile"
  | "review.version"
  | "review.qcGate"
  | "review.qcReassessmentRequired"
  | "review.qcObsNone"
  | "review.qcPolicyRequired"
  | "review.qcMetricName"
  | "review.qcMetricValue"
  | "review.qcValueUnavailable"
  | "review.qcUnit"
  | "review.qcSourceVersion"
  | "review.qcSourceArtifact"
  | "review.qcNoArtifact"
  | "review.qcSaveObservation"
  | "review.qcObservations"
  | "review.qcReviewerNote"
  | "review.qcRuleResults"
  | "review.qcAssess"
  | "review.saving"
  | "review.assessing"
  | "review.latestAssessment"
  | "review.noAssayProfile"
  | "review.qcInvalidValue"
  | "review.qcObservationSaved"
  | "review.qcAssessmentSaved"
  | "review.qcSaveFailed"
  | "review.qcAssessFailed"
  | "review.roleChecking"
  | "review.permissionsUnavailable"
  | "review.caseWriteRoleHelp"
  | "review.signatoryRoleHelp"
  | "review.evidence"
  | "review.evidenceNone"
  | "review.acmg"
  | "review.linkEvidence"
  | "review.selectStrength"
  | "review.strengthRequired"
  | "review.evidenceRequired"
  | "review.accept"
  | "review.modify"
  | "review.reject"
  | "review.criteriaNone"
  | "review.relevance"
  | "review.reportabilityNone"
  | "review.confirmation"
  | "review.confirmationHelp"
  | "review.confirmationReviewRoleHelp"
  | "review.confirmationRequired"
  | "review.saveConfirmation"
  | "review.followup"
  | "review.followupNone"
  | "review.addFollowup"
  | "review.secondary"
  | "review.secondaryHelp"
  | "review.current"
  | "review.saveDecision"
  | "review.signout"
  | "review.signoutHelp"
  | "review.start"
  | "review.approve"
  | "review.more"
  | "review.actionsNone"
  | "cases.identifierPlaceholder"
  | "cases.indicationPlaceholder"
  | "cases.specimenPlaceholder"
  | "cases.refreshing"
  | "cases.creating"
  | "cases.registering"
  | "review.analysisPlaceholder"
  | "review.hpoLabelPlaceholder"
  | "review.memberPlaceholder"
  | "review.linkSpecimen"
  | "review.genotypePlaceholder"
  | "review.inheritancePlaceholder"
  | "review.rationalePlaceholder"
  | "review.methodPlaceholder"
  | "review.resultPlaceholder"
  | "review.laboratoryPlaceholder"
  | "review.accessionPlaceholder"
  | "review.performedAtPlaceholder"
  | "review.confirmationNotesPlaceholder"
  | "review.followActionPlaceholder"
  | "review.followNotesPlaceholder"
  | "review.policyNamePlaceholder"
  | "review.policyVersionPlaceholder"
  | "review.policyRationalePlaceholder"
  | "review.signoutPlaceholder"
  | "reports.rationalePlaceholder"
  | "cases.refresh"
  | "cases.orgHelp"
  | "cases.specimenHelp"
  | "cases.uploadHelp"
  | "cases.validationHelp"
  | "cases.indexHelp"
  | "cases.continue"
  | "cases.continueIndex"
  | "cases.skipIndex"
  | "cases.openWorkspace"
  | "cases.openDossier"
  | "cases.dossierTitle"
  | "cases.dossierNotFound"
  | "cases.dossierNoSpecimens"
  | "cases.dossierNoFiles"
  | "cases.dossierNoAnalyses"
  | "cases.dossierStartFromWorkspace"
  | "cases.dossierNoReports"
  | "cases.dossierReportsLead"
  | "cases.dossierSignedHash"
  | "cases.dossierOpenReports"
  | "cases.dossierProvenanceNote"
  | "cases.dossierReportsUnavailable"
  | "cases.dossierLargeDownloadRequiresStreaming"
  | "cases.dossierDownloadComplete"
  | "workspace.updatedAt"
  | "workspace.downloading"
  | "cases.readyHelp"
  | "cases.readyDetail"
  | "cases.invalidPrimary"
  | "cases.chooseVcf"
  | "cases.chooseIndex"
  | "cases.expectedPairing"
  | "cases.validationPassed"
  | "cases.backDashboard"
  | "cases.caseIdentifier"
  | "cases.clinicalIndication"
  | "cases.phaseOneStep"
  | "cases.phaseTwoStep"
  | "cases.phaseThreeStep"
  | "cases.phaseFourOptionalIndex"
  | "cases.phaseFiveReady"
  | "cases.specimenNotSpecified"
  | "cases.specimenCount"
  | "cases.analysis"
  | "cases.noAnalysis"
  | "cases.referenceGenome"
  | "cases.validationUploadHelp"
  | "cases.supportedFiles"
  | "cases.originalArtifact"
  | "cases.indexPairing"
  | "cases.indexExtension"
  | "cases.readyCheckHelp"
  | "cases.readyDetailText"
  | "cases.invalidPrimaryText"
  | "reports.loading"
  | "reports.refresh"
  | "reports.finalized"
  | "reports.reviewRequired"
  | "reports.decisions"
  | "reports.reportable"
  | "reports.selectedDecision"
  | "reports.selectDecision"
  | "reports.versionLabel"
  | "reports.supersedes"
  | "reports.downloadFailed"
  | "reports.messageLoadCase"
  | "reports.messageAnalysisRequired"
  | "reports.messageLoad"
  | "reports.messageEvaluate"
  | "reports.messageReason"
  | "reports.messageFinalized"
  | "reports.messageGenerate"
  | "reports.messageFinalize"
  | "reports.messageSignoutReason"
  | "reports.messageErrorEvaluate"
  | "reports.messageErrorGenerate"
  | "reports.messageErrorFinalize"
  | "reports.messageRefreshFailed"
  | "review.all"
  | "review.loading"
  | "review.refreshQueue"
  | "review.visibleVariants"
  | "review.totalVariants"
  | "review.queuePagination"
  | "review.of"
  | "review.previousPage"
  | "review.nextPage"
  | "review.evidenceCount"
  | "review.criteriaCount"
  | "review.populationCount"
  | "review.noAnalysisFirst"
  | "review.loadQueueFailed"
  | "review.loadClinicalFailed"
  | "review.resolveCaseFailed"
  | "review.startMessage"
  | "review.pedigreeMemberAdded"
  | "review.pedigreeRelationshipAdded"
  | "review.segregationRecorded"
  | "review.inheritanceRecorded"
  | "review.phenotypeAdded"
  | "review.confirmationVersioned"
  | "review.followupRecorded"
  | "review.secondaryVersioned"
  | "review.pending"
  | "review.inReview"
  | "review.moreEvidence"
  | "review.approved"
  | "review.pathogenic"
  | "review.likelyPathogenic"
  | "review.vus"
  | "review.likelyBenign"
  | "review.benign"
  | "review.report"
  | "review.reviewDisposition"
  | "review.doNotReport"
  | "review.notDetermined"
  | "reports.validationDisclaimer";


export const messages: Record<CatalogLanguage, Record<TranslationKey, string>> = {
  en: {
    "review.pending": "PENDING",
    "review.inReview": "IN_REVIEW",
    "review.moreEvidence": "MORE_EVIDENCE",
    "review.approved": "APPROVED",
    "review.pathogenic": "PATHOGENIC",
    "review.likelyPathogenic": "LIKELY_PATHOGENIC",
    "review.vus": "VUS",
    "review.likelyBenign": "LIKELY_BENIGN",
    "review.benign": "BENIGN",
    "review.report": "REPORT",
    "review.reviewDisposition": "REVIEW",
    "review.doNotReport": "DO_NOT_REPORT",
    "review.notDetermined": "NOT_DETERMINED",
    "review.all": "All",
    "review.loading": "Loading…",
    "review.refreshQueue": "Refresh clinical queue",
    "review.visibleVariants": "visible variants",
    "review.totalVariants": "total",
    "review.queuePagination": "Review queue pages",
    "review.of": "of",
    "review.previousPage": "Previous page",
    "review.nextPage": "Next page",
    "review.evidenceCount": "evidence",
    "review.criteriaCount": "criteria",
    "review.populationCount": "population",
    "review.noAnalysisFirst": "Enter an Analysis ID or open a completed analysis first.",
    "review.loadQueueFailed": "Unable to load review queue.",
    "review.loadClinicalFailed": "Unable to load clinical interpretation.",
    "review.resolveCaseFailed": "Unable to resolve the selected case.",
    "review.startMessage": "Human review started.",
    "review.pedigreeMemberAdded": "Pedigree member added.",
    "review.pedigreeRelationshipAdded": "Pedigree relationship added.",
    "review.segregationRecorded": "Segregation observation recorded.",
    "review.inheritanceRecorded": "Inheritance assessment recorded as review context; no ACMG strength was assigned automatically.",
    "review.phenotypeAdded": "Phenotype observation added to the case context.",
    "review.confirmationVersioned": "Confirmation record versioned.",
    "review.followupRecorded": "Follow-up plan recorded.",
    "review.secondaryVersioned": "Secondary-finding decision versioned.",
    "cases.backDashboard": "Back to dashboard",
    "cases.caseIdentifier": "Case identifier",
    "cases.clinicalIndication": "Clinical indication",
    "cases.phaseOneStep": "STEP 01",
    "cases.phaseTwoStep": "STEP 02",
    "cases.phaseThreeStep": "STEP 03",
    "cases.phaseFourOptionalIndex": "STEP 04 · OPTIONAL INDEX",
    "cases.phaseFiveReady": "STEP 05 · READY CHECK",
    "cases.specimenNotSpecified": "Type not specified",
    "cases.specimenCount": "specimen(s)",
    "cases.analysis": "Analysis",
    "cases.noAnalysis": "No analysis yet",
    "cases.referenceGenome": "Reference genome",
    "cases.validationUploadHelp": "Validation runs against the actual uploaded content. No mock variant data is generated.",
    "cases.supportedFiles": "Supported:",
    "cases.originalArtifact": "The original artifact is preserved and SHA-256 is calculated from the uploaded content.",
    "cases.indexPairing": "Expected pairing:",
    "cases.indexExtension": ".tbi or .csi",
    "cases.readyCheckHelp": "Confirm the case is internally consistent before starting scientific analysis.",
    "cases.readyDetailText": "The primary VCF passed structural validation and has an explicit genome build. You can proceed to the existing Variant workflow.",
    "cases.invalidPrimaryText": "The primary variant artifact is not valid. Resolve the validation failure before starting analysis.",
    "reports.loading": "Loading…",
    "reports.refresh": "Refresh",
    "reports.finalized": "FINALIZED",
    "reports.reviewRequired": "REVIEW REQUIRED",
    "reports.decisions": "decisions",
    "reports.reportable": "reportable",
    "reports.selectedDecision": "Selected decision",
    "reports.selectDecision": "Select a decision",
    "reports.versionLabel": "Version",
    "reports.supersedes": "Supersedes",
    "reports.downloadFailed": "Download failed",
    "reports.messageLoadCase": "Unable to resolve the selected case.",
    "reports.messageAnalysisRequired": "Enter or open an Analysis ID first.",
    "reports.messageLoad": "Unable to load reporting workspace.",
    "reports.messageEvaluate": "Reportability proposals evaluated. Final dispositions still require authorized human review.",
    "reports.messageReason": "A reportability review reason is required.",
    "reports.messageFinalized": "Reportability disposition finalized and audited.",
    "reports.messageGenerate": "Immutable report artifact generated as a draft.",
    "reports.messageFinalize": "Report approved/sign-out recorded. A newer final report supersedes the prior final version.",
    "reports.messageSignoutReason": "Use the review reason field for report sign-out.",
    "reports.messageErrorEvaluate": "Unable to evaluate reportability.",
    "reports.messageErrorGenerate": "Unable to generate report.",
    "reports.messageErrorFinalize": "Report finalization failed.",
    "reports.messageRefreshFailed": "The action succeeded, but the latest status could not be loaded. Refresh to confirm it.",
    "cases.refresh": "Refresh cases",
    "cases.orgHelp": "The case is created inside your authenticated organization. Organization ownership is determined by the server.",
    "cases.specimenHelp": "A variant file must be associated with a specimen before it can enter the Phase 1 workflow.",
    "cases.uploadHelp": "Supported: .vcf, .vcf.gz, and .vcf.bgz. The original artifact is preserved and SHA-256 is calculated from the uploaded content.",
    "cases.validationHelp": "Validation runs against the actual uploaded content. No mock variant data is generated.",
    "cases.indexHelp": "Indexes are associated with the validated primary VCF. An index file alone is never treated as a variant dataset.",
    "cases.continue": "Continue",
    "cases.continueIndex": "Continue to index",
    "cases.skipIndex": "Skip index & review",
    "cases.openWorkspace": "Open Variant workspace",
    "cases.openDossier": "Open case dossier",
    "cases.dossierTitle": "Case dossier",
    "cases.dossierNotFound": "This case could not be loaded.",
    "cases.dossierNoSpecimens": "No specimens are registered for this case.",
    "cases.dossierNoFiles": "No files are stored for this case yet.",
    "cases.dossierNoAnalyses": "No analyses have been created for this case.",
    "cases.dossierStartFromWorkspace": "Open the workspace to upload input data or continue setup.",
    "cases.dossierNoReports": "No reports are available for this case yet.",
    "cases.dossierReportsLead": "Reports are grouped by analysis and version; signed report hashes remain visible here.",
    "cases.dossierSignedHash": "Signed SHA-256",
    "cases.dossierOpenReports": "Open report workflow",
    "cases.dossierProvenanceNote": "This dossier summarizes case-linked records. Use Audit to inspect the persisted event history and provenance details.",
    "cases.dossierReportsUnavailable": "Report records could not be loaded",
    "cases.dossierLargeDownloadRequiresStreaming": "This file is larger than 512 MiB. Use a browser with save-to-disk streaming support to avoid buffering the entire file in memory.",
    "cases.dossierDownloadComplete": "Download completed.",
    "workspace.updatedAt": "Last updated",
    "workspace.downloading": "Preparing download…",
    "cases.readyHelp": "Confirm the case is internally consistent before starting scientific analysis.",
    "cases.readyDetail": "The primary VCF passed structural validation and has an explicit genome build. You can proceed to the existing Variant workflow.",
    "cases.invalidPrimary": "The primary variant artifact is not valid. Resolve the validation failure before starting analysis.",
    "cases.chooseVcf": "Choose a VCF / VCF.GZ / VCF.BGZ file",
    "cases.chooseIndex": "Choose .tbi or .csi",
    "cases.expectedPairing": "Expected pairing: ",
    "cases.validationPassed": "The primary VCF passed structural validation and has an explicit genome build. You can proceed to the existing Variant workflow.",
    "cases.eyebrow": "SIRALOOM VARIANT · CASE INTAKE",
    "cases.title": "New genomic case",
    "cases.lead": "Create a case, register its specimen, and validate the VCF before analysis.",
    "cases.back": "Back to dashboard",
    "cases.registry": "CASE REGISTRY",
    "cases.existing": "Existing cases",
    "cases.registryHelp": "Select a previously created case to continue its persisted workflow.",
    "cases.none": "No cases found",
    "cases.createHelp": "Create a case below. Cases are stored server-side in your organization.",
    "cases.actionFailed": "Action could not be completed",
    "cases.info": "Case information",
    "cases.identifier": "Case identifier",
    "cases.indication": "Clinical indication",
    "cases.create": "Create case",
    "cases.specimen": "Register specimen",
    "cases.specimenIdentifier": "Specimen identifier",
    "cases.specimenType": "Specimen type",
    "cases.vcfSampleName": "VCF sample name",
    "cases.registered": "Registered specimens",
    "cases.typeUnspecified": "Type not specified",
    "cases.upload": "Upload variant dataset",
    "cases.reference": "Reference genome",
    "cases.index": "Add a tabix/CSI index",
    "cases.ready": "Review ingestion",
    "cases.caseState": "Case state",
    "cases.readyAnalysis": "Ready for analysis",
    "cases.validationDiagnostics": "Validation diagnostics",
    "cases.blood": "Blood",
    "cases.saliva": "Saliva",
    "cases.buccal": "Buccal",
    "cases.tissue": "Tissue",
    "cases.other": "Other",
    "cases.case": "Case",
    "cases.specimenLabel": "Specimen",
    "cases.build": "Build",
    "cases.primaryValidation": "Primary validation",
    "cases.indexLabel": "Index",
    "cases.validatedSuccessfully": "validated successfully.",
    "cases.validationWarnings": "Warnings",
    "cases.sourceOnlyFormatFields": "Source-only FORMAT fields",
    "cases.sourceOnlyFormatFieldsPolicy": "Values remain in the immutable uploaded VCF and are not propagated to normalized small-variant records.",
    "cases.failedValidation": "was stored but failed validation.",
    "reports.eyebrow": "GOVERNED REPORTING",
    "reports.title": "Reports & sign-out",
    "reports.lead": "Finalize reportability, generate versioned reports, and record authorized sign-out.",
    "reports.analysisId": "Analysis ID",
    "reports.type": "Report type",
    "reports.clinical": "Clinical interpretation",
    "reports.analytical": "Complete analytical",
    "reports.evaluate": "Evaluate reportability",
    "reports.generate": "Generate draft",
    "reports.section": "REPORTABILITY",
    "reports.none": "No reportability decisions",
    "reports.help": "Evaluate the analysis to create versioned policy proposals.",
    "reports.human": "HUMAN REPORTABILITY REVIEW",
    "reports.noSelected": "No decision selected",
    "reports.selectHelp": "Choose a reportability record to review its policy rationale and finalize its disposition.",
    "reports.variant": "Variant",
    "reports.disposition": "Disposition",
    "reports.reviewVersion": "Review version",
    "reports.policy": "POLICY RATIONALE",
    "reports.finalDisposition": "Final disposition",
    "reports.rationale": "Reviewer rationale",
    "reports.finalize": "Finalize reportability",
    "reports.versions": "REPORT VERSIONS",
    "reports.lineage": "Immutable report lineage",
    "reports.noReports": "No reports generated",
    "reports.reportHelp": "Generate a clinical or analytical draft after the analysis is available.",
    "reports.pdf": "PDF",
    "reports.signout": "Approve / sign out",
    "reports.authorizationChecking": "Checking your laboratory permissions…",
    "reports.authorizationUnavailable": "Your permissions could not be confirmed. Report actions are unavailable.",
    "reports.writeRoleHelp": "Reportability evaluation and draft generation require an assigned case write role.",
    "reports.signoutRoleHelp": "Only authorized laboratory signatories can finalize reportability or sign out reports.",
    "audit.eyebrow": "GOVERNANCE · AUDIT",
    "audit.title": "Audit & provenance",
    "audit.lead": "Tenant-scoped case history with persisted workflow, evidence, reviewer, report, and provenance events.",
    "audit.open": "Open workspace",
    "audit.history": "CASE HISTORY",
    "audit.refresh": "Refresh",
    "audit.none": "No cases",
    "audit.help": "Create or load a case from the Cases page.",
    "audit.openCases": "Open cases",
    "audit.timeline": "TIMELINE",
    "audit.eventsNone": "No audit events",
    "audit.selectHelp": "Select a case with persisted activity.",
    "review.eyebrow": "SIRALOOM VARIANT · CLINICAL REVIEW",
    "review.title": "Clinical interpretation workspace",
    "review.lead": "Review phenotype, family context, variant evidence, classification, and reportability for each case.",
    "review.open": "Open variant workspace",
    "review.analysisId": "Analysis ID",
    "review.status": "Review status",
    "review.classification": "Classification",
    "review.reportability": "Reportability",
    "review.refresh": "Refresh clinical queue",
    "review.queue": "CLINICAL QUEUE",
    "review.none": "No review candidates",
    "review.refreshHelp": "Run a completed interpretation and refresh.",
    "review.select": "Select a variant",
    "review.dossier": "The clinical review dossier will appear here.",
    "review.clinicalClassification": "Clinical classification",
    "review.build": "Build",
    "review.noIndication": "No clinical indication recorded.",
    "review.hpo": "Observed HPO phenotype",
    "review.hpoNone": "No HPO observations recorded for this case.",
    "review.present": "Present",
    "review.phenotypeState": "Observation state",
    "review.stateAbsent": "Absent",
    "review.stateExcluded": "Excluded after assessment",
    "review.stateUnknown": "Unknown",
    "review.stateNotAssessed": "Not assessed",
    "review.addingHpo": "Adding…",
    "review.addHpo": "Add HPO observation",
    "review.phenotype": "Phenotype match & gene–disease relationship",
    "review.phenotypeMatchStatus": "Ontology overlap status",
    "review.phenotypeMatchTerms": "Patient terms matching disease annotations",
    "review.phenotypeMatchUnvalidated": "This term overlap is limited context for human review. It has not been clinically validated and must not be used alone for diagnosis, classification, or sign-out.",
    "review.phenotypeMatchNoTerms": "No present patient phenotype terms matched the disease annotations under the pinned ontology.",
    "review.hpoaAssertions": "HPO disease-phenotype assertions",
    "review.hpoaDisease": "Disease identifier",
    "review.hpoaNot": "NOT reported",
    "review.hpoaReported": "Reported",
    "review.hpoaEvidence": "Evidence code",
    "review.hpoaFrequency": "Source frequency",
    "review.hpoaOnset": "Onset",
    "review.hpoaSex": "Sex context",
    "review.hpoaReviewOnly": "Source assertions are shown for review; they are not a validated diagnostic score or classification.",
    "review.hpoaPatientComparison": "Patient and disease-phenotype context",
    "review.hpoaPatientComparisonMethod": "Comparison method",
    "review.hpoaOntologyRelease": "Pinned HPO release",
    "review.hpoaPresentVsNot": "Present patient finding overlaps a source NOT assertion",
    "review.hpoaPresentVsZeroFrequency": "Present patient finding overlaps a zero-frequency source observation",
    "review.hpoaPresentVsNotAndFrequency": "Present patient finding overlaps a source NOT assertion and frequency context",
    "review.hpoaPresentVsHpoExcluded": "Present patient finding overlaps the HPO Excluded frequency category (0%)",
    "review.hpoaPresentVsZeroPercent": "Present patient finding overlaps a source frequency of 0%",
    "review.hpoaPresentVsZeroOfN": "Present patient finding overlaps a cohort observation of zero among N individuals",
    "review.hpoaZeroFrequencyCaveat": "Frequency observations are not the same as a source NOT assertion. Preserve the frequency format and denominator when assessing its evidence.",
    "review.hpoaAbsentVsReported": "Patient finding marked absent overlaps a disease-annotated feature",
    "review.hpoaPatientTerm": "Patient term",
    "review.hpoaSourceTerm": "Source term",
    "review.hpoaQualifier": "Source qualifier",
    "review.hpoaComparisonReviewOnly": "Potential discrepancies are context for human review. They are not diagnostic conclusions, validated phenotype scores, or classification criteria.",
    "review.hpoaContradictoryPatientTerms": "Patient terms with conflicting recorded states",
    "review.hpoaUnresolvedPatientTerms": "Patient HPO terms not resolved by the pinned ontology",
    "review.hpoaUnresolvedSourceTerms": "Source HPO terms not resolved by the pinned ontology",
    "review.hpoaNonPhenotypicSkipped": "Non-phenotypic HPOA assertions skipped",
    "review.provenance": "Resource and query provenance",
    "review.resourceId": "Resource ID",
    "review.requestDigest": "Request SHA-256",
    "review.responseDigest": "Response SHA-256",
    "review.sourceRecord": "Source record",
    "review.geneDiseaseNone": "No gene–disease context evidence attached.",
    "review.inheritance": "INHERITANCE, PEDIGREE & SEGREGATION",
    "review.family": "Family structure",
    "review.familyHelp": "Record relatives explicitly rather than burying pedigree data in free-text case context.",
    "review.familyNone": "No pedigree members recorded.",
    "review.parentChild": "Parent–child relationships",
    "review.relationshipNone": "No parent–child relationships recorded.",
    "review.addRelationship": "Add relationship",
    "review.segregation": "Variant segregation observations",
    "review.segregationNone": "No variant-specific family observations recorded.",
    "review.familyMember": "Family member",
    "review.zygosity": "Zygosity",
    "review.phase": "Phase",
    "review.phenotypeStatus": "Phenotype status",
    "review.recordObservation": "Record observation",
    "review.inheritanceAssessment": "Inheritance review status",
    "review.inheritanceHelp": "Family observations are recorded for qualified review. SIRALOOM does not calculate inheritance compatibility or an ACMG/ClinGen criterion from this information.",
    "review.assessModels": "Record for review",
    "review.noModel": "No model assessment has been recorded.",
    "review.context": "VARIANT, POPULATION & TECHNICAL CONTEXT",
    "review.variant": "Variant",
    "review.gene": "Gene",
    "review.transcriptSelection": "Transcript selection",
    "review.transcriptConsequences": "Transcript consequences",
    "review.annotationOptions": "Annotation options",
    "review.annotationResponseHash": "Annotation response SHA-256",
    "review.population": "Population observations",
    "review.populationNone": "No population observations.",
    "review.qc": "Technical QC",
    "review.qcNone": "No variant-level QC fields were exposed by the annotation provider.",
    "review.assay": "ASSAY & TECHNICAL QUALITY GATE",
    "review.assayProfile": "Assay profile",
    "review.assayHelp": "QC thresholds are laboratory/assay-specific. SIRALOOM records the profile and provenance; it does not invent universal clinical cut-offs.",
    "review.profile": "Profile",
    "review.version": "Version",
    "review.qcGate": "QC gate",
    "review.qcReassessmentRequired": "QC observations or assay settings changed; reassessment is required before sign-out.",
    "review.qcObsNone": "No technical QC observations recorded for this analysis.",
    "review.qcPolicyRequired": "Record laboratory-provided measurements. A gate is assessed only against the assigned assay profile; missing values stay unavailable.",
    "review.qcMetricName": "QC metric name",
    "review.qcMetricValue": "QC metric value (leave blank if unavailable)",
    "review.qcValueUnavailable": "Unavailable",
    "review.qcUnit": "Unit",
    "review.qcSourceVersion": "Source or policy version",
    "review.qcSourceArtifact": "Source artifact (optional)",
    "review.qcNoArtifact": "No source artifact linked",
    "review.qcSaveObservation": "Record QC observation",
    "review.qcObservations": "Technical QC observations",
    "review.qcReviewerNote": "Reviewer note",
    "review.qcRuleResults": "Assay rule results",
    "review.qcAssess": "Assess against assay rules",
    "review.saving": "Saving…",
    "review.assessing": "Assessing…",
    "review.latestAssessment": "Latest assessment",
    "review.noAssayProfile": "No assay profile",
    "review.qcInvalidValue": "Enter a valid number or leave the measurement unavailable.",
    "review.qcObservationSaved": "QC observation recorded.",
    "review.qcAssessmentSaved": "Assay QC assessment recorded.",
    "review.qcSaveFailed": "Unable to record QC observation.",
    "review.qcAssessFailed": "Unable to assess technical QC.",
    "review.roleChecking": "Checking laboratory permissions…",
    "review.permissionsUnavailable": "Permissions could not be confirmed. Editing controls are unavailable.",
    "review.caseWriteRoleHelp": "Case notes, pedigree, QC observations, confirmation, and follow-up changes require an assigned case write role.",
    "review.signatoryRoleHelp": "Secondary-finding decisions require an authorized laboratory signatory role.",
    "review.evidence": "CLINVAR / CLINGEN / LITERATURE / FUNCTIONAL",
    "review.evidenceNone": "No literature or functional/computational context evidence is attached to this variant.",
    "review.acmg": "ACMG / CLINGEN HUMAN ASSESSMENT",
    "review.linkEvidence": "Link supporting/contradictory evidence",
    "review.selectStrength": "Select criterion strength",
    "review.strengthRequired": "Select an explicit criterion strength before accepting or modifying it.",
    "review.evidenceRequired": "Link at least one persisted evidence record before accepting or modifying this criterion.",
    "review.accept": "Accept",
    "review.modify": "Modify",
    "review.reject": "Reject",
    "review.criteriaNone": "No ACMG criteria persisted.",
    "review.relevance": "CLINICAL RELEVANCE, CONFIRMATION & FOLLOW-UP",
    "review.reportabilityNone": "No reportability decision has been generated.",
    "review.confirmation": "Orthogonal confirmation",
    "review.confirmationHelp": "A reviewer records the laboratory's confirmation decision. Required confirmations block report release until completed or explicitly waived with rationale.",
    "review.confirmationReviewRoleHelp": "Only assigned clinical reviewers can mark confirmation complete, waive it, or decide it is not required.",
    "review.confirmationRequired": "Confirmation required",
    "review.saveConfirmation": "Save confirmation",
    "review.followup": "Follow-up plan",
    "review.followupNone": "No variant-specific follow-up actions recorded.",
    "review.addFollowup": "Add follow-up",
    "review.secondary": "Secondary finding governance",
    "review.secondaryHelp": "Secondary findings are a separate policy-controlled workflow. SIRALOOM does not silently apply a gene list or treat secondary findings as primary diagnostic reportability.",
    "review.current": "Current",
    "review.saveDecision": "Save decision",
    "review.signout": "SIGN-OUT GATE & AUDIT TRAIL",
    "review.signoutHelp": "Approval remains a human governance action. Report finalization is separately gated by final classifications and final reportability decisions.",
    "review.start": "Start review",
    "review.approve": "Approve classification",
    "review.more": "Request more evidence",
    "review.actionsNone": "No reviewer actions yet.",
    "cases.identifierPlaceholder": "e.g. SRL-2026-0001",
    "cases.indicationPlaceholder": "Clinical question or indication relevant to this analysis",
    "cases.specimenPlaceholder": "e.g. SP-0001",
    "cases.refreshing": "Refreshing…",
    "cases.creating": "Creating…",
    "cases.registering": "Registering…",
    "review.analysisPlaceholder": "Analysis UUID",
    "review.hpoLabelPlaceholder": "Optional phenotype label",
    "review.memberPlaceholder": "Member ID e.g. FATHER",
    "review.linkSpecimen": "Link case specimen (optional)",
    "review.genotypePlaceholder": "Genotype e.g. 0/1, 1/1, 0/0",
    "review.inheritancePlaceholder": "Optional reviewer note on inheritance interpretation",
    "review.rationalePlaceholder": "Reviewer rationale",
    "review.methodPlaceholder": "Method e.g. Sanger",
    "review.resultPlaceholder": "Result e.g. CONFIRMED",
    "review.laboratoryPlaceholder": "Laboratory",
    "review.accessionPlaceholder": "Accession / case ID",
    "review.performedAtPlaceholder": "Confirmation performed date and time",
    "review.confirmationNotesPlaceholder": "Confirmation notes",
    "review.followActionPlaceholder": "Action e.g. genetic counselling",
    "review.followNotesPlaceholder": "Follow-up notes / outcome",
    "review.policyNamePlaceholder": "Policy name",
    "review.policyVersionPlaceholder": "Policy version",
    "review.policyRationalePlaceholder": "Policy-specific rationale",
    "review.signoutPlaceholder": "Document the classification approval or request-for-evidence rationale.",
    "reports.rationalePlaceholder": "Document the laboratory basis for the final reportability decision.",
    "app.workspace": "Clinical Workspace",
    "app.governance": "Review & Governance",
    "nav.dashboard": "Overview",
    "nav.operations": "Operations",
    "nav.cases": "Cases",
    "nav.variantWorkspace": "Variant Workbench",
    "nav.reviewQueue": "Review Queue",
    "nav.reports": "Reports",
    "nav.audit": "Audit & Provenance",
    "nav.settings": "Workspace Settings",
    "nav.signOut": "Sign out",
    "nav.signOutFailed": "Sign out failed. Please retry.",
    "language.label": "Language",
    "language.english": "English",
    "language.arabic": "Arabic",
    "language.bilingual": "Bilingual",
    "session.checking": "Checking secure session…",
    "session.unavailable": "SIRALOOM cannot verify your laboratory access right now. Protected case data is hidden until the connection is restored.",
    "session.retry": "Retry access check",
    "development.notice": "Development mode: Firebase client configuration is absent. Production requires Firebase authentication and server-side membership provisioning.",
    "dashboard.eyebrow": "DASHBOARD",
    "dashboard.title": "Laboratory workspace",
    "dashboard.lead": "Open a case, continue an analysis, or resolve the next review task.",
    "dashboard.operationalView": "Operational overview",
    "dashboard.totalCases": "Cases",
    "dashboard.totalCasesHint": "Cases visible to your organization",
    "dashboard.activeAnalyses": "Active analyses",
    "dashboard.activeAnalysesHint": "Queued, running, blocked, or awaiting review",
    "dashboard.needsAttention": "Needs attention",
    "dashboard.needsAttentionHint": "Blocked, failed, or review-required analyses",
    "dashboard.unreadNotifications": "Unread notifications",
    "dashboard.unreadNotificationsHint": "Resource and reanalysis notices",
    "dashboard.worklist": "Worklist",
    "dashboard.recentCases": "Recent cases",
    "dashboard.recentCasesHint": "Open a case dossier to inspect its files, analyses, reports, and history.",
    "dashboard.viewAllCases": "View all cases",
    "dashboard.lastUpdated": "Updated",
    "dashboard.createCase": "Create a case",
    "dashboard.attention": "Attention",
    "dashboard.notifications": "Notifications",
    "dashboard.unread": "unread",
    "dashboard.noNotifications": "No notifications are available.",
    "dashboard.openNotification": "Open",
    "dashboard.markRead": "Mark read",
    "dashboard.notificationsPreviewLimit": "Showing the latest eight notifications. Open the relevant case or Resources page for details.",
    "dashboard.infrastructure": "Infrastructure",
    "dashboard.capacityUnavailable": "Storage telemetry unavailable",
    "dashboard.capacityUnavailableHint": "Check deployment health and storage configuration. No capacity is inferred when the API does not provide metrics.",
    "dashboard.storageNotWritable": "Not writable",
    "dashboard.caseDataUnavailable": "Case worklist unavailable",
    "dashboard.notificationDataUnavailable": "Notifications unavailable",
    "dashboard.actionFailed": "Action failed",
    "dashboard.cases.title": "Cases",
    "dashboard.cases.body": "Case-centered intake and longitudinal analysis history.",
    "dashboard.cases.link": "Open cases →",
    "dashboard.variant.title": "Variant service",
    "dashboard.variant.body": "Existing implementation workspace for analysis, review, reports, and audit.",
    "dashboard.variant.link": "Open workspace →",
    "dashboard.review.title": "Clinical review",
    "dashboard.review.body": "Prioritized interpretation queue with evidence-linked ACMG review and versioned decisions.",
    "dashboard.review.link": "Open review queue →",
    "settings.eyebrow": "GOVERNANCE · CONFIGURATION",
    "settings.title": "Settings",
    "settings.lead": "Manage organization access and inspect the active service connection.",
    "settings.identity": "IDENTITY",
    "settings.currentSession": "Current session",
    "settings.email": "Email",
    "settings.role": "Role",
    "settings.userId": "User ID",
    "settings.organization": "Organization",
    "settings.entitlement": "Entitlement",
    "settings.loadingSession": "Loading authenticated session…",
    "settings.service": "SERVICE",
    "settings.backendConnection": "Backend connection",
    "settings.api": "API",
    "settings.health": "Health",
    "settings.serverControlled": "Scientific resources and workflow configuration remain server-controlled. This page does not expose unsafe client-side overrides.",
    "settings.activeContext": "ACTIVE CONTEXT",
    "settings.browserContext": "Browser workflow context",
    "settings.caseId": "Case ID",
    "settings.analysisId": "Analysis ID",
    "settings.contextNote": "Selecting a case from the Cases registry updates this context automatically.",
    "settings.unableToLoad": "Unable to load settings.",
    "public.about": "About SIRALOOM",
    "public.services": "Platform",
    "public.contact": "Contact",
    "public.signIn": "Sign in",
    "public.startTrial": "Start free trial",
    "public.privacy": "Privacy",
    "public.terms": "Terms",
    "public.brand.tagline": "Turning complexity into coherence.",
    "public.home.eyebrow": "GENOMIC PLATFORM",
    "public.home.title": "A connected platform for genomic laboratory work.",
    "public.home.lead": "Case-centered software for genomic analysis, evidence review, reporting, and controlled reanalysis.",
    "public.home.platform.eyebrow": "THE SIRALOOM PLATFORM",
    "public.home.platform.title": "Built to bring the genomic laboratory together.",
    "public.home.platform.body": "A case-centered platform for VCF intake, analysis orchestration, variant interpretation, human review, reporting, and reanalysis.",
    "public.home.lifecycle.eyebrow": "THE LIFECYCLE",
    "public.home.lifecycle.title": "From case to reanalysis.",
    "public.home.lifecycle.body": "A continuous record that carries the case through analysis, interpretation, review, reporting, and back into reanalysis as knowledge and clinical context change.",
    "public.home.lifecycle.steps": "CASE · ANALYSIS · ANNOTATION · EVIDENCE · CLASSIFICATION · REVIEW · REPORT · REANALYSIS",
    "public.home.product.eyebrow": "THE FIRST PRODUCT",
    "public.home.product.title": "SIRALOOM Variant",
    "public.home.product.body": "Manage the variant lifecycle from case intake and normalization through annotation, evidence, classification, review, reporting, and reanalysis.",
    "public.home.traceable.title": "Traceable by design",
    "public.home.traceable.body": "Case context, artifacts, workflow state, evidence, review actions, and report versions remain connected to the record.",
    "public.home.review.title": "Built for review",
    "public.home.review.body": "Computational outputs support interpretation; qualified reviewers retain the decision-making role and its rationale.",
    "public.home.extend.title": "Designed to extend",
    "public.home.extend.body": "Variant is the first product on a stable platform core—not an isolated tool.",
    "public.about.eyebrow": "ABOUT SIRALOOM",
    "public.about.title": "Software for the genomic laboratory workflow.",
    "public.about.lead": "SIRALOOM is a connected software environment for genomic laboratories, bringing the systems, records, and workflow stages surrounding interpretation into a coherent, case-centered workspace.",
    "public.about.core.title": "Why SIRALOOM",
    "public.about.core.body": "Genomic work spans intake, analysis, annotation, evidence review, classification, reporting, and reanalysis. SIRALOOM connects these stages around the case so scientific context and operational state remain visible together.",
    "public.about.review.title": "Human judgment remains central",
    "public.about.review.body": "The platform organizes computational evidence and workflow state to support qualified laboratory review. It does not replace professional interpretation, laboratory validation, or clinical governance.",
    "public.services.eyebrow": "THE PLATFORM",
    "public.services.title": "A shared foundation for genomic laboratory workflows.",
    "public.services.variant.eyebrow": "THE FIRST PRODUCT",
    "public.services.variant.title": "SIRALOOM Variant",
    "public.services.variant.body": "A case-centered workflow for variant interpretation, from VCF intake and quality gates through normalization, annotation, population context, evidence, ACMG assessment, human review, reporting, and reanalysis.",
    "public.services.variant.link": "Explore SIRALOOM Variant →",
    "public.services.future": "The platform is designed to extend to additional genomic workflows as validated capabilities are introduced.",
    "public.variant.eyebrow": "SIRALOOM VARIANT",
    "public.variant.title": "A controlled workflow for variant interpretation.",
    "public.variant.lead": "Keep the original input, computational processing, evidence, interpretation, review decisions, report versions, and provenance connected to the same case record.",
    "public.variant.case": "Case",
    "public.variant.validate": "Validation",
    "public.variant.normalize": "Normalization",
    "public.variant.evidence": "Evidence",
    "public.variant.review": "Review",
    "public.variant.report": "Report",
    "public.variant.note": "Workflow execution and scientific outputs remain subject to configured resources, laboratory validation, applicable guidance, and qualified review.",
    "public.variant.create": "Start free trial",
    "public.contact.eyebrow": "CONTACT SIRALOOM",
    "public.contact.title": "Talk to the SIRALOOM team.",
    "public.contact.lead": "Questions about the platform, laboratory evaluation, deployment, or collaboration can be directed to the SIRALOOM team.",
    "public.contact.note": "Direct contact handling has not yet been configured for this deployment.",
    "public.privacy.eyebrow": "PRIVACY",
    "public.privacy.title": "Privacy principles",
    "public.privacy.body": "SIRALOOM is designed around controlled access, organization-scoped records, and auditable activity. Laboratories and organizations using the platform are responsible for configuring access, retention, governance, and applicable regulatory obligations for their intended use.",
    "public.terms.eyebrow": "TERMS",
    "public.terms.title": "Use of SIRALOOM",
    "public.terms.body": "SIRALOOM provides software for genomic laboratory workflows and decision support. The platform itself is not a substitute for laboratory validation, qualified professional interpretation, or jurisdiction-specific regulatory requirements.",
    "public.pricing": "Pricing",
    "public.platform.eyebrow": "THE SIRALOOM PLATFORM",
    "public.platform.title": "One connected foundation for the work surrounding genomic interpretation.",
    "public.platform.lead": "SIRALOOM organizes the operational and scientific record around the case, carrying workflow state, artifacts, evidence, review, reporting, and provenance through the lifecycle.",
    "public.platform.caseTitle": "Case-centered",
    "public.platform.caseBody": "The case remains the anchor for specimens, analyses, variants, evidence, review actions, reports, and subsequent reanalysis.",
    "public.platform.workflowTitle": "Workflow-aware",
    "public.platform.workflowBody": "Validation, normalization, annotation, population context, evidence, classification, review, and reporting are represented as controlled stages rather than disconnected screens.",
    "public.platform.governanceTitle": "Reviewable and traceable",
    "public.platform.governanceBody": "Important computational and human actions are retained within the case record so the interpretation state can be reconstructed.",
    "public.pricing.eyebrow": "PRICING",
    "public.pricing.title": "Choose the SIRALOOM model for your laboratory.",
    "public.pricing.lead": "SIRALOOM pricing is structured around how a laboratory evaluates, operates, and deploys the platform. Exact commercial terms are provided according to the selected deployment model.",
    "public.pricing.trialTitle": "Free Trial",
    "public.pricing.trialBody": "Evaluate the SIRALOOM workflow through a trial workspace before moving to laboratory deployment.",
    "public.pricing.trialCta": "Start free trial",
    "public.pricing.labTitle": "Laboratory",
    "public.pricing.labBody": "For laboratories moving from evaluation to an operational variant interpretation workflow with organizational access and controlled case work.",
    "public.pricing.labCta": "Talk to us",
    "public.pricing.enterpriseTitle": "Enterprise / On-Premise",
    "public.pricing.enterpriseBody": "For organizations requiring enterprise deployment, governed infrastructure, or an on-premise operating model.",
    "public.pricing.enterpriseCta": "Contact SIRALOOM",
    "public.pricing.note": "Pricing and deployment terms depend on the selected service model, infrastructure requirements, and organizational scope.",
    "auth.local.body": "Sign in with the account your laboratory administrator created for you on this SIRALOOM installation.",
    "auth.local.help": "Forgotten your password or locked out? Contact your SIRALOOM administrator.",
    "auth.oidc.body": "This SIRALOOM installation uses your organization's single sign-on.",
    "auth.oidc.signIn": "Sign in with your organization",
    "setup.eyebrow": "INSTALLATION SETUP",
    "setup.title": "Set up your SIRALOOM installation",
    "setup.body": "Create your laboratory and its first administrator. This page is available only once, before any laboratory exists.",
    "setup.organization": "Laboratory or organization name",
    "setup.displayName": "Your name",
    "setup.confirmPassword": "Confirm password",
    "setup.passwordPolicy": "Use at least {n} characters combining three of: lowercase, uppercase, digits and symbols.",
    "setup.passwordMismatch": "The passwords do not match.",
    "setup.failed": "Setup could not be completed.",
    "setup.create": "Create laboratory and administrator",
    "setup.completeTitle": "Setup is complete",
    "setup.completeBody": "This installation already has a laboratory. Sign in, or ask your administrator for an invitation.",
    "invite.local.body": "Enter the invited email address and choose a password to create your account. If you already have an account on this installation, enter its password.",
    "review.pointsTitle": "ACMG/AMP evidence points",
    "review.pointsTotal": "Total",
    "review.pointsPathogenic": "Pathogenic",
    "review.pointsBenign": "Benign",
    "review.pointsStandalone": "BA1 stand-alone benign",
    "review.pointsScale": "Tavtigian et al. 2020 scale: Pathogenic ≥10 · Likely pathogenic 6–9 · VUS 0–5 · Likely benign −1 to −6 · Benign ≤−7",
    "review.ruleSet": "Rule set",
    "review.ruleSetBaseline": "ACMG/AMP 2015 + ClinGen SVI",
    "nav.triage": "Variant triage",
    "triage.kicker": "PRIORITISATION",
    "triage.title": "Variant triage",
    "triage.lead": "Inheritance-aware filtering and tiers decide what to curate first. Triage never classifies and never removes variants from the case record.",
    "triage.noAnalysis": "Select an analysis in the variant workspace first.",
    "triage.failed": "Triage could not be completed.",
    "triage.model": "Mode of inheritance",
    "triage.model.ANY": "Any",
    "triage.model.AUTOSOMAL_DOMINANT": "Autosomal dominant",
    "triage.model.AUTOSOMAL_RECESSIVE": "Autosomal recessive (incl. possible compound heterozygous)",
    "triage.model.X_LINKED": "X-linked",
    "triage.panel": "Gene panel (comma separated; empty = all genes)",
    "triage.maxAf": "Maximum population frequency",
    "triage.maxAfDefault": "Laboratory default for the selected model",
    "triage.lowImpact": "Include low-impact variants (synonymous, splice region)",
    "triage.run": "Run triage",
    "triage.candidates": "candidates",
    "triage.analysed": "variants analysed",
    "triage.basis": "Basis",
    "triage.threshold": "threshold",
    "triage.col.tier": "Tier",
    "triage.col.gene": "Gene",
    "triage.col.variant": "Variant",
    "triage.col.consequence": "Consequence",
    "triage.col.zygosity": "Zygosity",
    "triage.col.frequency": "Frequency",
    "triage.col.clinvar": "ClinVar",
    "triage.col.classification": "Classification",
    "triage.col.reasons": "Why",
    "triage.curate": "Curate",
    "nav.panels": "Gene panels",
    "panels.kicker": "TEST SCOPE",
    "nav.specifications": "ACMG specifications",
    "specs.kicker": "CLASSIFICATION RULES",
    "specs.title": "ClinGen specifications",
    "specs.lead": "Imported ClinGen VCEP specifications publish their thresholds as text. Enter each numeric parameter the automated criteria use, citing the specification text verbatim (the number must appear in the quote) or your laboratory SOP. Saving withdraws automation approval until a director re-approves the specification.",
    "specs.gene": "Gene",
    "specs.filter": "Filter",
    "specs.status": "Status",
    "specs.configured": "Configured",
    "specs.laboratoryDefined": "Laboratory-defined",
    "specs.criterionText": "Specification text",
    "specs.sourceType": "Source",
    "specs.fromSpecification": "Specification text (verbatim)",
    "specs.fromPolicy": "Laboratory policy (SOP)",
    "specs.quote": "Quote",
    "specs.policyReference": "SOP reference",
    "specs.reason": "Reason",
    "specs.save": "Save configuration",
    "specs.saved": "configuration saved; re-approval required",
    "specs.reapprove": "Approve for automation",
    "specs.reapproveReason": "Approval reason",
    "specs.reapprovalRequired": "This specification is not approved for automated assessment. Review the configuration below, then approve it.",
    "specs.approved": "Approved for automation",
    "specs.select": "Open",
    "specs.none": "No ClinGen specifications imported.",
    "panels.title": "Gene panels",
    "panels.lead": "Versioned gene panels define the genes analysed for a case. Import from PanelApp (online, or from an exported file for offline laboratories) or define a laboratory panel. Triage uses the green (diagnostic-grade) genes of the panels selected for the case.",
    "panels.importTitle": "Import from PanelApp",
    "panels.source": "Source",
    "panels.panelId": "PanelApp panel ID",
    "panels.version": "Version",
    "panels.latest": "Latest",
    "panels.offlineFile": "Offline: exported PanelApp JSON (optional)",
    "panels.import": "Import panel",
    "panels.labTitle": "Laboratory panel",
    "panels.name": "Name",
    "panels.genes": "Genes",
    "panels.create": "Create panel",
    "panels.library": "Panel library",
    "panels.greenGenes": "green genes",
    "panels.selected": "Selected for case",
    "panels.useForCase": "Use for current case",
    "triage.panelOverride": "Genes (empty = genes of the panels selected for this case)",
    "triage.runPrioritisation": "Run phenotype prioritisation (Exomiser)",
    "triage.prioritisationQueued": "Phenotype prioritisation queued. Run triage again when it completes.",
    "triage.prioritisation": "Phenotype prioritisation",
    "triage.noPrioritisation": "No phenotype prioritisation yet: candidates are ordered by tier, impact and rarity.",
    "triage.col.phenotype": "Phenotype rank",
    "triage.combined": "combined",
    "triage.phenotypeScore": "phenotype",
    "nav.quality": "QC & coverage",
    "nav.reanalysis": "Reanalysis inbox",
    "nav.pedigree": "Pedigree",
    "quality.kicker": "TECHNICAL QUALITY",
    "quality.title": "QC & coverage",
    "quality.lead": "Technical QC gate for the analysis and per-gene coverage of the case's panel genes, reported as limitations in the final report.",
    "quality.gate": "QC gate",
    "quality.noAssessment": "No QC assessment recorded yet.",
    "quality.observations": "Observations",
    "quality.coverageImport": "Import per-gene coverage",
    "quality.coverageHelp": "Tab- or comma-separated: gene, % of bases at or above the minimum depth, mean depth (optional). Produced by the laboratory's own validated pipeline (e.g. mosdepth or Picard HsMetrics).",
    "quality.minDepth": "Minimum depth",
    "quality.coverageFile": "Coverage file",
    "quality.genesRecorded": "genes recorded",
    "quality.coverageGaps": "Coverage gaps in genes in scope",
    "quality.threshold": "Threshold",
    "quality.noPanel": "No panel selected: all reported genes are in scope",
    "family.kicker": "06b · CLINGEN FAMILY EVIDENCE",
    "family.title": "De novo and in trans points calculator",
    "family.denovoHelp": "ClinGen SVI PS2/PM6 v1.1: points per unrelated proband by phenotype specificity and confirmed parentage; 0.5 Supporting, 1 Moderate, 2 Strong, 4 Very strong. A gene-specific VCEP rule takes precedence.",
    "family.pm3Help": "ClinGen SVI PM3 v1.0: points per affected proband by the other allele and phase; homozygous capped at 1, VUS at 0.5; 0.5 Supporting, 1 Moderate, 2 Strong, 4 Very strong.",
    "family.proband": "Proband",
    "family.phenotype": "Phenotypic consistency",
    "family.parentageConfirmed": "Parentage confirmed",
    "family.otherAllele": "Other allele",
    "family.phaseConfirmed": "Confirmed in trans",
    "family.addProband": "Add proband",
    "family.recessive": "Recessive gene, no second P/LP variant",
    "family.calculate": "Calculate",
    "family.points": "points",
    "family.notMet": "Threshold not met",
    "family.use": "Use as suggested strength",
    "quality.identity": "Sample identity (sex and trio checks)",
    "quality.identityHelp": "Genetic sex from chrX genotypes (bcftools +guess-ploidy) compared with the recorded sex; autosomal Mendelian consistency of the proband–father–mother trio (bcftools +mendelian2). The maximum trio error rate is your laboratory's validated threshold.",
    "quality.maxTrioError": "Max trio error rate",
    "quality.runIdentity": "Run checks",
    "quality.identityQueued": "Sample identity checks queued; reload in a moment.",
    "quality.sample": "Sample",
    "quality.recordedSex": "Recorded sex",
    "quality.inferredSex": "Genetic sex",
    "quality.xSites": "chrX sites",
    "quality.status": "Status",
    "quality.noIdentity": "No sample identity checks have been run for this analysis.",
    "quality.trio": "Trio",
    "quality.mendelianErrors": "Mendelian errors",
    "quality.genesWithCoverage": "genes with coverage",
    "quality.meanDepth": "Mean depth",
    "quality.noGaps": "No gene below the threshold",
    "quality.notReported": "No coverage reported",
    "quality.reportNote": "These gaps are listed in the report limitations.",
    "reanalysis.kicker": "REANALYSIS",
    "reanalysis.title": "Reanalysis inbox",
    "reanalysis.lead": "Cases affected by new resource releases (ClinVar, gnomAD, VEP, rules) or new clinical information. Each reanalysis creates a new, traceable analysis; amended reports follow the normal review and sign-out.",
    "reanalysis.trigger": "Trigger",
    "reanalysis.reason": "Reason",
    "reanalysis.fromStep": "From step",
    "reanalysis.status": "Status",
    "reanalysis.created": "Created",
    "reanalysis.execute": "Start reanalysis",
    "reanalysis.started": "Reanalysis started.",
    "reanalysis.none": "No reanalysis candidates.",
    "pedigree.kicker": "FAMILY",
    "pedigree.title": "Pedigree",
    "pedigree.lead": "Family structure for the current case, used for inheritance and segregation evidence.",
    "pedigree.noCase": "Select a case first.",
    "pedigree.none": "No pedigree members recorded for this case.",
    "pedigree.legend": "Square = male, circle = female, diamond = unknown sex; filled = affected, hatched = unknown status; red arrow = proband; ✓ = sampled.",
    "auth.workspaceContext": "Genomic laboratory workspace",
    "auth.secure": "SECURE ACCESS",
    "auth.login.title": "Sign in to your workspace",
    "auth.signup.trialTitle": "Start your SIRALOOM trial",
    "auth.signup.orgTitle": "Create your SIRALOOM account",
    "auth.login.body": "Use your laboratory-approved account.",
    "auth.signup.trialBody": "No payment method required. Your workspace is created automatically once you verify your identity.",
    "auth.signup.orgBody": "Your organization workspace is created automatically once you verify your identity.",
    "auth.google": "Continue with Google",
    "auth.or": "or",
    "auth.email": "Email",
    "auth.password": "Password",
    "auth.working": "Working…",
    "auth.signIn": "Sign in",
    "auth.startTrial": "Start Free Trial",
    "auth.createAccount": "Create account",
    "auth.resetPassword": "Reset password",
    "auth.newUser": "New to SIRALOOM?",
    "auth.startFreeTrial": "Start a free trial",
    "auth.haveAccount": "Already have an account?",
    "auth.firebaseMissing": "Firebase is not configured for this deployment.",
    "auth.failed": "Authentication could not be completed.",
    "auth.invalidCredentials": "The email address or password is incorrect.",
    "auth.invalidEmail": "Enter a valid email address.",
    "auth.weakPassword": "Choose a password that meets the account security requirements.",
    "auth.accessRestricted": "This account is not currently authorized for a SIRALOOM workspace. Contact your laboratory administrator.",
    "auth.sessionUnavailable": "SIRALOOM could not verify workspace access. Check the service connection and sign in again.",
    "auth.enterEmail": "Enter your email address first.",
    "auth.resetSent": "If an account uses this address, a password-reset email will be sent.",
    "auth.resetFailed": "Unable to send reset email.",
    "auth.googleFailed": "Google sign-in could not be completed.",
    "auth.signOutFailed": "Could not sign out. Please try again.",
    "auth.orgSwitch": "Setting up a production laboratory account instead?",
    "onboarding.secure": "SECURE ACCESS REQUIRED",
    "onboarding.trialEyebrow": "SIRALOOM FREE TRIAL",
    "onboarding.orgEyebrow": "ORGANIZATION ONBOARDING",
    "onboarding.trialTitle": "Your trial workspace is ready to be created",
    "onboarding.orgTitle": "Set up your laboratory workspace",
    "onboarding.trialBody": "SIRALOOM will automatically create your private trial workspace. No payment method is required.",
    "onboarding.orgBody": "SIRALOOM will create the organization and assign you the initial administrator role server-side.",
    "onboarding.labName": "Laboratory name",
    "onboarding.optional": "optional",
    "onboarding.verifyBody": "We need your verified email before creating the workspace. Check your inbox for the Firebase verification email.",
    "onboarding.checking": "Checking…",
    "onboarding.verified": "I’ve verified my email",
    "onboarding.resend": "Resend verification email",
    "onboarding.create": "Start Free Trial",
    "onboarding.createOrg": "Create organization",
    "onboarding.creating": "Creating workspace…",
    "onboarding.signOut": "Sign out",
    "onboarding.returnSignIn": "Return to sign in",
    "onboarding.accessRequired": "Secure access required",
    "onboarding.signInFirst": "Please sign in before starting your SIRALOOM workspace.",
    "onboarding.firebaseMissing": "Firebase is not configured for this deployment.",
    "onboarding.verifySent": "Verification email sent.",
    "onboarding.verifyCheckFailed": "Unable to check email verification. Please try again.",
    "onboarding.verifyFailed": "Unable to send the verification email. Please try again.",
    "onboarding.notVerified": "Your email is not verified yet. Open the Firebase verification email and try again.",
    "onboarding.createFailed": "Unable to create your SIRALOOM workspace.",
    "invite.checking": "Checking invitation…",
    "invite.firebaseMissing": "Firebase authentication is not configured for this deployment.",
    "invite.unavailable": "Invitation unavailable",
    "invite.eyebrow": "SIRALOOM organization access",
    "invite.title": "Accept laboratory invitation",
    "invite.description": "This invitation can only be accepted by the verified Firebase account whose email address was invited.",
    "invite.tokenMissing": "This invitation link is missing its token.",
    "invite.verifyRequired": "Verify your Firebase email before accepting the invitation.",
    "invite.acceptFailed": "Unable to accept invitation.",
    "invite.verificationSent": "Verification email sent. Verify your address, then return to this invitation.",
    "invite.resendFailed": "Unable to send verification email.",
    "invite.signIn": "Sign in to continue",
    "invite.resend": "Resend verification email",
    "invite.accepting": "Accepting…",
    "invite.accept": "Accept invitation",
    "invite.switchAccount": "Use a different account",
    "workflow.case": "Case",
    "workflow.specimen": "Specimen",
    "workflow.variantFile": "Variant file",
    "workflow.index": "Index",
    "workflow.review": "Review",
    "workflow.inputValidation": "Input validation",
    "workflow.normalization": "Normalization",
    "workflow.annotation": "Annotation",
    "workflow.population": "Population context",
    "workflow.evidence": "Evidence",
    "workflow.acmg": "ACMG assessment",
    "workflow.humanReview": "Human review",
    "workflow.reportability": "Reportability",
    "workflow.report": "Report",
    "workflow.caseHistory": "Case history",
    "workflow.stageDetails": "Technical stage details",
    "workspace.eyebrow": "GENOMIC INTERPRETATION WORKSPACE",
    "workspace.subtitle": "VCF → evidence → review → report",
    "workspace.title": "A controlled workspace for case-based variant interpretation.",
    "workspace.lead": "Track analysis progress, inspect variant evidence, resolve review gates, and retrieve reports and provenance from the case record.",
    "workspace.startCase": "Start a case",
    "workspace.caseIdentifier": "Case identifier",
    "workspace.clinicalIndication": "Clinical indication",
    "workspace.registerSpecimen": "Register specimen",
    "workspace.vcfIntake": "VCF intake",
    "workspace.selectSpecimen": "Select a registered specimen…",
    "workspace.vcfSpecimenOptional": "Specimen for this VCF (optional for sites-only files)",
    "workspace.inputPersisted": "Input is persisted before analysis begins.",
    "workspace.registerInput": "Register input",
    "workspace.startAnalysis": "Start analysis",
    "workspace.durableWorkflow": "Durable workflow",
    "audit.analysesCount": "analyses",
    "dashboard.apiError": "API error",
    "triage.dataVersion": "data",
    "audit.casesCount": "cases",
    "audit.eventsCount": "events",
    "audit.casesLoadFailed": "Unable to load cases.",
    "audit.historyLoadFailed": "Unable to load audit history.",
    "reports.signedSha": "Signed SHA-256",
    "reports.finalizeFailed": "Unable to finalize reportability.",
    "caseAccess.read": "Read",
    "caseAccess.write": "Write",
    "caseAccess.review": "Review",
    "caseAccess.reportsLoadFailed": "Unable to load reports.",
    "caseAccess.loadFailed": "Unable to load case access.",
    "caseAccess.updated": "Case access updated.",
    "caseAccess.revoked": "Case access revoked.",
    "caseAccess.updateFailed": "Unable to update case access.",
    "caseAccess.kicker": "LABORATORY ACCESS",
    "caseAccess.title": "Case access",
    "caseAccess.revoke": "Revoke",
    "caseAccess.noMembers": "No active members.",
    "resources.retire": "Retire",
    "resources.retired": "Resource retired.",
    "resources.retireReasonPrompt": "Reason for retirement (minimum 10 characters)",
    "resources.stagingMax": "Resource staging max",
    "resources.notBuildSpecific": "Not build-specific",
    "resources.locationCachePlaceholder": "Blank = lab-managed resource cache",
    "resources.resourcesCount": "resources",
    "resources.allStatuses": "All statuses",
    "resources.allTypes": "All types",
    "resources.noChecksum": "No checksum",
    "resources.maxReleaseSize": "Maximum release size",
    "resources.attempt": "Attempt",
    "resources.pendingCount": "pending",
    "resources.qualification": "Qualification",
    "resources.supportedProfiles": "supported profiles",
    "resources.sizeRequired": "Release size in bytes required.",
    "resources.checksumRequired": "Publisher SHA-256 (64 characters) required.",
    "resources.metadataObject": "Metadata must be a JSON object.",
    "resources.resetTemplate": "Reset template",
    "resources.working": "Working…",
    "resources.decisionPlaceholder": "Decision rationale",
    "resources.profileId": "Profile ID",
    "resources.assay": "Assay",
    "settings.day": "day",
    "settings.days": "days",
    "settings.creating": "Creating…",
    "settings.createInvitation": "Create invitation",
    "settings.invitationLinkNote": "Single-use credential; not stored by SIRALOOM.",
    "settings.checking": "Checking…",
    "settings.memberRole": "Role",
    "settings.memberStatus": "Status",
    "settings.membersLoadFailed": "Unable to load members.",
    "settings.emailRequired": "Email required.",
    "settings.invitationCreated": "Invitation created.",
    "settings.invitationFailed": "Unable to create invitation.",
    "settings.membershipUpdated": "Membership updated.",
    "settings.membershipFailed": "Unable to update membership.",
    "settings.membersRefreshFailed": "Unable to refresh members.",
    "settings.orgAccess": "ORGANIZATION ACCESS",
    "settings.labMembers": "Laboratory members",
    "settings.noMembers": "No members.",
    "settings.adminProtected": "Managed by another organization administrator.",
    "settings.inviteStaff": "Invite staff",
    "settings.expiresIn": "Expires in",
    "settings.invitationLink": "Invitation link",
    "cases.invalidPrimaryShort": "Primary VCF failed validation.",
    "cases.continueToIndex": "Continue to index",
    "cases.callerReviewReason": "Caller pipeline validated by the laboratory; documented field convention accepted.",
    "cases.loadFailed": "Unable to load case.",
    "cases.created": "Case created.",
    "cases.loaded": "Case loaded.",
    "cases.createFailed": "Case creation failed.",
    "cases.specimenRequired": "Specimen ID required.",
    "cases.specimenFailed": "Specimen registration failed.",
    "cases.uploadingIndex": "Uploading and validating index…",
    "cases.uploadingVcf": "Uploading and validating VCF…",
    "cases.uploadFailed": "Upload failed.",
    "cases.specimenSelect": "Specimen",
    "cases.notSupplied": "Not supplied",
    "review.rationaleRequired": "Rationale required",
    "review.proband": "Proband",
    "review.sampled": "Sampled",
    "review.sex": "Sex",
    "review.parent": "Parent",
    "review.parentMember": "Parent",
    "review.childMember": "Child",
    "review.currentVersion": "Current version",
    "review.noConfirmationRecord": "No confirmation record",
    "review.due": "due",
    "review.consent": "consent",
    "review.caseKicker": "CASE",
    "review.unspecifiedSource": "Unspecified source",
    "review.governanceLoadFailed": "Unable to load clinical governance.",
    "review.pedigreeLoadFailed": "Unable to load pedigree.",
    "review.startFailed": "Unable to start review.",
    "review.criterionFailed": "Criterion review failed.",
    "review.reasonFirst": "Decision reason required.",
    "review.approvedVersioned": "Classification approved.",
    "review.moreEvidenceRequested": "Additional evidence requested.",
    "review.actionFailed": "Review action failed.",
    "review.memberFailed": "Unable to add family member.",
    "review.relationshipFailed": "Unable to add relationship.",
    "review.segregationFailed": "Unable to save segregation observation.",
    "review.inheritanceFailed": "Unable to assess inheritance.",
    "review.phenotypeFailed": "Unable to add phenotype.",
    "review.confirmationFailed": "Unable to save confirmation.",
    "review.followUpFailed": "Unable to save follow-up.",
    "review.secondaryFailed": "Unable to save secondary-finding decision.",
    "review.s01": "01 · CLINICAL QUESTION",
    "review.s02": "02 · PHENOTYPE & DISEASE",
    "review.s03": "03 · INHERITANCE & SEGREGATION",
    "review.addMember": "Add member",
    "review.noGenotype": "No genotype",
    "review.caseInheritanceContext": "Case inheritance context",
    "review.noCaseInheritance": "None recorded.",
    "review.s04": "04 · VARIANT & POPULATION",
    "review.noData": "No data",
    "review.s05": "05 · ASSAY & QUALITY",
    "review.notAssigned": "Not assigned",
    "review.s05b": "06 · CLINVAR / CLINGEN / LITERATURE / FUNCTIONAL",
    "review.s06": "07 · ACMG / CLINGEN ASSESSMENT",
    "review.noAutomatedRationale": "No automated rationale.",
    "review.s07": "08 · REPORTABILITY, CONFIRMATION & FOLLOW-UP",
    "review.reportabilityDecision": "Reportability",
    "review.s08": "09 · SIGN-OUT & AUDIT TRAIL",
    "workspace.reanalysisQueued": "Reanalysis queued",
    "workspace.criterionSaved": "review saved",
    "workspace.reportDraftGenerated": "Report draft generated",
    "workspace.unread": "unread",
    "workspace.analysisVersion": "Analysis",
    "workspace.attempt": "Attempt",
    "workspace.inputSize": "Input",
    "workspace.estimatedForStep": "Estimated for this step",
    "workspace.resource": "Resource",
    "workspace.required": "required",
    "workspace.annotationCheckpoints": "Annotation checkpoints",
    "workspace.started": "Started",
    "workspace.lastUpdate": "Last update",
    "workspace.searchingPubmed": "Searching PubMed…",
    "workspace.searchPubmed": "Search PubMed",
    "workspace.literatureNoMatch": "No citation candidates",
    "workspace.citationCandidates": "citation candidates",
    "workspace.population": "Population",
    "workspace.manualReassessmentRequired": "Documented reassessment with linked evidence required before approval.",
    "workspace.reportTitle": "SIRALOOM Variant Report",
    "workspace.chooseVcf": "Select VCF (.vcf, .vcf.gz, .vcf.bgz)",
    "workspace.loadCase": "Load case",
    "workspace.createCase": "Create case",
    "workspace.reanalysisReason": "Laboratory-requested case reanalysis",
    "workspace.reanalysisFailed": "Unable to start reanalysis.",
    "workspace.changeAwareFailed": "Unable to start change-aware reanalysis.",
    "workspace.reviewStartFailed": "Unable to start review.",
    "workspace.pubmedNoMatch": "PubMed: no matches.",
    "workspace.pubmedRetrieved": "PubMed citation candidates retrieved for curation.",
    "workspace.pubmedFailed": "PubMed search failed. Check the PubMed resource configuration.",
    "workspace.criterionReviewFailed": "Criterion review failed.",
    "workspace.moreEvidenceFailed": "Request for more evidence failed.",
    "workspace.approvalFailed": "Approval failed.",
    "workspace.reportGenerationFailed": "Report generation failed.",
    "workspace.navClinicalContext": "Clinical context",
    "workspace.navPhenotypes": "Phenotypes",
    "workspace.indicationPlaceholder": "Hereditary cancer evaluation",
    "workspace.specimenId": "Specimen ID",
    "workspace.referenceGenome": "Reference genome",
    "workspace.humanActionRequired": "Action required",
    "workspace.nextRequiredAction": "Next action",
    "workspace.openNextStep": "Open",
    "workspace.literatureDiscovery": "Literature",
    "workspace.annotatedGene": "Gene",
    "workspace.noGeneSymbol": "No annotated gene.",
    "workspace.openPubmed": "PubMed",
    "workspace.criterionReasonPlaceholder": "Rationale",
    "workspace.approvalReasonPlaceholder": "Basis for decision",
    "clinicalIntake.revision": "Revision",
    "clinicalIntake.noRevision": "No revision",
    "clinicalIntake.savedNotice": "saved",
    "clinicalIntake.saving": "Saving…",
    "clinicalIntake.saveDraft": "Save draft",
    "clinicalIntake.refreshing": "Refreshing…",
    "clinicalIntake.refresh": "Refresh",
    "clinicalIntake.history": "Revision history",
    "clinicalIntake.phenotypeReview": "Phenotype review",
    "clinicalIntake.familyReview": "Family history review",
    "clinicalIntake.recordedBy": "Recorded by",
    "clinicalIntake.loadFailed": "Unable to load clinical context.",
    "clinicalIntake.saveFailed": "Unable to save clinical context.",
    "clinicalIntake.kicker": "PRE-ANALYSIS · CLINICAL CONTEXT",
    "clinicalIntake.title": "Referral and clinical assessment",
    "clinicalIntake.referralContext": "Referral",
    "clinicalIntake.indication": "Indication",
    "clinicalIntake.indicationPlaceholder": "Reason for referral",
    "clinicalIntake.question": "Clinical question",
    "clinicalIntake.questionPlaceholder": "Diagnostic question",
    "clinicalIntake.summary": "Clinical summary",
    "clinicalIntake.summaryPlaceholder": "History, course and investigations",
    "clinicalIntake.ageSection": "Age at assessment",
    "clinicalIntake.ageValue": "Age",
    "clinicalIntake.agePlaceholder": "Age",
    "clinicalIntake.ageUnit": "Age unit",
    "clinicalIntake.ageAsOf": "Age as of",
    "clinicalIntake.priorTesting": "Prior testing",
    "clinicalIntake.addPriorTest": "Add test",
    "clinicalIntake.testType": "Test",
    "clinicalIntake.performedOn": "Date",
    "clinicalIntake.laboratory": "Laboratory",
    "clinicalIntake.accession": "Accession",
    "clinicalIntake.resultStatus": "Result",
    "clinicalIntake.artifactId": "Linked artifact ID",
    "clinicalIntake.artifactPlaceholder": "Artifact UUID",
    "clinicalIntake.sourceReference": "Source reference",
    "clinicalIntake.sourceReferencePlaceholder": "Report ID",
    "clinicalIntake.resultSummary": "Result summary",
    "clinicalIntake.resultSummaryPlaceholder": "Result summary",
    "clinicalIntake.testPlaceholder": "Chromosomal microarray",
    "clinicalIntake.removeTest": "Remove",
    "clinicalIntake.noPriorTests": "No prior tests recorded.",
    "clinicalIntake.differentials": "Differential diagnoses",
    "clinicalIntake.addDifferential": "Add diagnosis",
    "clinicalIntake.system": "Terminology system",
    "clinicalIntake.systemPlaceholder": "http://snomed.info/sct",
    "clinicalIntake.code": "Code",
    "clinicalIntake.display": "Diagnosis",
    "clinicalIntake.certainty": "Certainty",
    "clinicalIntake.clinicalStatus": "Clinical status",
    "clinicalIntake.removeDifferential": "Remove",
    "clinicalIntake.noDifferentials": "No differential diagnoses recorded.",
    "clinicalIntake.attestations": "Review attestation",
    "clinicalIntake.phenotypeReviewStatus": "Phenotype review",
    "clinicalIntake.familyReviewStatus": "Family history review",
    "clinicalIntake.phenotypeNote": "Phenotype review note",
    "clinicalIntake.phenotypeNotePlaceholder": "Required if not assessed or no findings",
    "clinicalIntake.familyNote": "Family history note",
    "clinicalIntake.familyNotePlaceholder": "Required if not assessed or no findings",
    "clinicalIntake.notApplicableReason": "Not-applicable reason",
    "clinicalIntake.notApplicablePlaceholder": "Required for not applicable",
    "clinicalIntake.sourceDocs": "Source documents (one per line)",
    "clinicalIntake.sourceDocsPlaceholder": "Accession or document IDs",
    "clinicalIntake.complete": "Complete",
    "clinicalIntake.markNotApplicable": "Not applicable",
    "clinicalIntake.noHistory": "No revisions recorded.",
    "phenotypeIntake.ontology": "HPO ontology",
    "phenotypeIntake.saved": "Observation saved",
    "phenotypeIntake.savedUnresolved": "Observation saved; HPO term requires review",
    "phenotypeIntake.familyMemberSubject": "Family member",
    "phenotypeIntake.saving": "Saving…",
    "phenotypeIntake.save": "Save observation",
    "phenotypeIntake.refreshing": "Refreshing…",
    "phenotypeIntake.refresh": "Refresh",
    "phenotypeIntake.recorded": "Recorded observations",
    "phenotypeIntake.proband": "proband",
    "phenotypeIntake.unresolvedTerm": "Unresolved term",
    "phenotypeIntake.observedAtMissing": "Observation time not recorded",
    "phenotypeIntake.onset": "Onset",
    "phenotypeIntake.severity": "Severity",
    "phenotypeIntake.severityTerm": "Severity term",
    "phenotypeIntake.loadFailed": "Unable to load phenotype observations.",
    "phenotypeIntake.saveFailed": "Unable to save phenotype observation.",
    "phenotypeIntake.ageInvalid": "Age values must be finite and non-negative.",
    "phenotypeIntake.ageUnitUnsupported": "Unsupported age unit.",
    "phenotypeIntake.kicker": "PRE-ANALYSIS · PHENOTYPE",
    "phenotypeIntake.title": "Phenotype observations",
    "phenotypeIntake.termSection": "Term and subject",
    "phenotypeIntake.termSearch": "HPO search",
    "phenotypeIntake.termSearchPlaceholder": "Clinical feature or HP:0000000",
    "phenotypeIntake.hpoId": "HPO ID",
    "phenotypeIntake.termLabel": "Term label",
    "phenotypeIntake.termLabelPlaceholder": "HPO label or clinician wording",
    "phenotypeIntake.subject": "Subject",
    "phenotypeIntake.subjectProband": "Proband",
    "phenotypeIntake.status": "Status",
    "phenotypeIntake.observedAt": "Observed at",
    "phenotypeIntake.searchResults": "HPO search results",
    "phenotypeIntake.ontologyUnavailable": "No qualified HPO release is active. Entered identifiers are stored as unresolved and require review.",
    "phenotypeIntake.characterization": "Characterization",
    "phenotypeIntake.onsetDescription": "Onset description",
    "phenotypeIntake.onsetPlaceholder": "Since infancy",
    "phenotypeIntake.onsetAge": "Onset age",
    "phenotypeIntake.onsetAgePlaceholder": "Age",
    "phenotypeIntake.ageUnit": "Age unit",
    "phenotypeIntake.resolutionAge": "Resolution age",
    "phenotypeIntake.resolutionAgePlaceholder": "Age",
    "phenotypeIntake.resolutionAgeUnit": "Resolution age unit",
    "phenotypeIntake.severityWording": "Severity",
    "phenotypeIntake.severityPlaceholder": "Severity",
    "phenotypeIntake.severityHpo": "Severity HPO ID",
    "phenotypeIntake.hpoOptional": "HP:0012828",
    "phenotypeIntake.laterality": "Laterality",
    "phenotypeIntake.temporal": "Temporal pattern",
    "phenotypeIntake.courseHpo": "Clinical course HPO ID",
    "phenotypeIntake.courseHpoPlaceholder": "HP:0031797",
    "phenotypeIntake.modifiers": "HPO modifiers",
    "phenotypeIntake.modifiersPlaceholder": "HP:0012832, HP:0025303",
    "phenotypeIntake.siteSection": "Anatomical site and frequency",
    "phenotypeIntake.siteSystem": "Terminology system",
    "phenotypeIntake.siteSystemPlaceholder": "http://snomed.info/sct",
    "phenotypeIntake.siteCode": "Site code",
    "phenotypeIntake.code": "Code",
    "phenotypeIntake.siteDisplay": "Site name",
    "phenotypeIntake.siteDisplayPlaceholder": "Site",
    "phenotypeIntake.episodes": "Episodes per period",
    "phenotypeIntake.count": "Count",
    "phenotypeIntake.periodValue": "Period",
    "phenotypeIntake.period": "Period",
    "phenotypeIntake.periodUnit": "Period unit",
    "phenotypeIntake.provenance": "Source",
    "phenotypeIntake.source": "Source type",
    "phenotypeIntake.reference": "Source reference",
    "phenotypeIntake.referencePlaceholder": "Document or accession ID",
    "phenotypeIntake.note": "Clinical note",
    "phenotypeIntake.notePlaceholder": "Clinical note",
    "phenotypeIntake.clear": "Clear",
    "phenotypeIntake.loading": "Loading…",
    "phenotypeIntake.none": "No observations recorded.",
    "phenotypeIntake.needsReview": "Terminology review required",
    "phenotypeIntake.attributes": "Clinical attributes",
    "phenotypeIntake.evidence": "Source evidence",
    "cases.callerReviewRequired": "Caller review required before analysis",
    "cases.callerReviewExplain": "This VCF uses a documented caller-specific field convention (for example DRAGEN Phred-scaled GP). A laboratory director must accept it under the laboratory's validated-pipeline SOP.",
    "cases.callerReviewAccept": "Accept as laboratory director",
    "cases.callerReviewSopPrompt": "SOP reference for the validated caller pipeline:",
    "cases.callerReviewRecorded": "Caller review recorded. The file can now be analysed.",
    "workspace.cancelAnalysis": "Cancel analysis",
    "workspace.cancelReasonPrompt": "Reason for cancelling this analysis (recorded in the audit trail):",
    "workspace.cancelRequested": "Cancellation requested. The analysis stops at the next safe point.",
    "workspace.analysisCancelled": "Analysis cancelled.",
    "workspace.analysisCancelFailed": "Unable to cancel the analysis.",
    "workspace.checkpointPersisted": "Checkpoint state is persisted server-side",
    "workspace.analyzedVariants": "Analyzed variants",
    "workspace.waitingAnalysis": "Waiting for a completed analysis",
    "workspace.variantsWillPopulate": "The table will populate from durable server state once annotation has produced variant records.",
    "workspace.completeReport": "COMPLETE VARIANT REPORT",
    "workspace.allAnalyzedVariants": "All analyzed variants",
    "workspace.completeReportLead": "Inspection layer for the laboratory team. This is separate from the concise clinical report.",
    "workspace.downloadCsv": "Download CSV",
    "workspace.downloadJson": "Download JSON",
    "workspace.noCompleteDataset": "No complete variant dataset yet",
    "workspace.completeDatasetPending": "It becomes available after annotation has produced persistent variant records.",
    "workspace.first100Note": "Showing the first 100 rows for interactive inspection. Download the complete CSV/JSON for the full dataset.",
    "workspace.variantEvidence": "Variant evidence",
    "workspace.noVariantSelected": "No variant selected",
    "workspace.selectVariantAfterAnalysis": "Select a variant after analysis completion.",
    "workspace.canonical": "Canonical",
    "workspace.normalization": "Normalization",
    "workspace.noEvidence": "No evidence records yet",
    "workspace.humanDecisionWorkspace": "Clinical review workspace",
    "workspace.reviewPending": "Review becomes available after interpretation",
    "workspace.automatedOutputProposed": "Computational output remains proposed until a reviewer acts.",
    "workspace.proposedCurrent": "Proposed / current",
    "workspace.startReview": "Start review",
    "workspace.accept": "Accept",
    "workspace.reject": "Reject",
    "workspace.criterionReviewReason": "Criterion review reason",
    "workspace.finalApprovalReason": "Final approval reason",
    "workspace.approveClassification": "Approve classification",
    "workspace.requestMoreEvidence": "Request more evidence",
    "workspace.generateReport": "Generate report",
    "workspace.noReviewActions": "No review actions yet.",
    "workspace.finalReport": "Final report",
    "workspace.noReportGenerated": "No report generated",
    "workspace.reportPending": "Report generation is downstream of reviewer-approved interpretation.",
    "workspace.reportSignoutReason": "Report sign-out rationale",
    "workspace.reportSignoutReasonRequired": "Enter the rationale for authorizing this report version.",
    "workspace.reportSignoutRoleHelp": "Your laboratory role cannot authorize report sign-out.",
    "workspace.reportSignoutRoleChecking": "Checking report authorization…",
    "workspace.finalizeReport": "Finalize report",
    "workspace.downloadPdf": "Download PDF",
    "workspace.caseTimeline": "Case timeline",
    "workspace.auditReconstructable": "Key workflow actions remain reconstructable from the case record.",
    "workspace.noAuditEvents": "No audit events yet",
    "workspace.exportHistory": "Export complete case history",
    "workspace.export": "Export",
    "workspace.status": "Status",
    "workspace.downloadHistoryZip": "Download case history ZIP",
    "workspace.ready": "Ready",
    "workspace.notSelected": "Not selected",
    "workspace.created": "Created",
    "workspace.new": "New",
    "workspace.loading": "Loading…",
    "workspace.checkingBackend": "Checking backend…",
    "workspace.backendConnected": "Backend connected",
    "workspace.reconnecting": "Reconnecting",
    "workspace.reviewRevision": "Review revision",
    "workspace.manualClassificationTitle": "Manual classification required",
    "workspace.manualClassificationHelp": "No applicable validated ACMG specification could be automated for this variant. Record a manual proposal with a documented rationale and evidence; it remains unapproved until the normal review process is completed.",
    "workspace.manualClassificationResult": "Proposed classification",
    "workspace.manualClassificationEvidence": "Supporting evidence",
    "workspace.manualClassificationRationale": "Manual rationale",
    "workspace.manualClassificationSubmit": "Save manual proposal",
    "workspace.manualClassificationSaved": "Manual proposal saved. Start review and obtain approval before reportability can proceed.",
    "workspace.manualClassificationEvidenceRequired": "Select supporting evidence and enter a documented rationale.",
    "workspace.manualClassificationFailed": "Unable to save the manual classification proposal.",
    "workspace.selectEvidence": "Select an evidence record",
    "workspace.classPathogenic": "Pathogenic",
    "workspace.classLikelyPathogenic": "Likely pathogenic",
    "workspace.classVus": "Variant of uncertain significance (VUS)",
    "workspace.classLikelyBenign": "Likely benign",
    "workspace.classBenign": "Benign",
    "workspace.noClassification": "No classification",
    "workspace.noAutomatedRationale": "No automated rationale recorded.",
    "workspace.reportArtifact": "Interpretation available in report artifact.",
    "workspace.queued": "Queued",
    "workspace.caseAndVcfFirst": "Create/select a case and choose a VCF first.",
    "workspace.errorLoadCase": "Unable to load case.",
    "workspace.errorCompleteReport": "Unable to load complete variant report.",
    "workspace.errorExportState": "Unable to read export state.",
    "workspace.errorVariantDetails": "Unable to load variant details.",
    "workspace.caseCreated": "Case created.",
    "workspace.caseLoaded": "Existing case loaded.",
    "workspace.caseCreationFailed": "Case creation failed.",
    "workspace.caseSpecimenRequired": "A case and specimen identifier are required.",
    "workspace.specimenRegistered": "Specimen registered to the case.",
    "workspace.specimenRegistrationFailed": "Specimen registration failed.",
    "workspace.specimenRequired": "Register or select a specimen before uploading the VCF.",
    "workspace.vcfSampleName": "Exact VCF sample name",
    "workspace.sampleNameUnavailable": "not mapped",
    "workspace.uploadFailed": "Upload failed.",
    "workspace.downloadFailed": "Download failed.",
    "workspace.caseVcfRequired": "Case and uploaded VCF are required.",
    "workspace.analysisQueued": "Analysis queued. You can close the browser; execution is server-side.",
    "workspace.analysisStartFailed": "Analysis start failed.",
    "workspace.reviewStarted": "Review started.",
    "workspace.reviewReasonRequired": "A review reason is required.",
    "workspace.reasonRequired": "A reason is required.",
    "workspace.moreEvidenceRequested": "More evidence requested; classification remains pending.",
    "workspace.approvalReasonRequired": "An approval reason is required.",
    "workspace.classificationApproved": "Classification approved.",
    "workspace.reportFinalized": "Report finalized.",
    "workspace.reportFinalizationFailed": "Report finalization failed.",
    "workspace.reportRefreshFailed": "Report sign-out succeeded, but the latest report status could not be loaded. Refresh to confirm it.",
    "workspace.exportQueued": "Complete case-history export queued. It is independent of the browser session.",
    "workspace.exportFailed": "Case export failed.",
    "workspace.backendReconnectingPrefix": "Backend reconnecting: ",
    "workspace.connectionUnavailable": "connection unavailable",
    "workspace.inputRegisteredPrefix": "Input validated and registered. SHA-256: ",
    "workspace.inputValidationFailedPrefix": "Input was stored but failed VCF validation; analysis cannot start. ",
    "workspace.downloadFailedPrefix": "Download failed: ",
    "workspace.variantsCount": "variants",
    "workspace.rowsCount": "rows",
    "workspace.eventsCount": "events",
    "workspace.unknown": "Unknown",
    "workspace.noData": "No data",
    "workspace.evidence": "Evidence",
    "workspace.unknownSource": "Unknown source",
    "workspace.unversioned": "unversioned",
    "workspace.service": "SERVICE 01",
    "workspace.pipeline": "Pipeline",
    "workspace.caseSection": "CASE",
    "workspace.caseId": "Case ID",
    "workspace.specimenSection": "SPECIMEN",
    "workspace.blood": "Blood",
    "workspace.saliva": "Saliva",
    "workspace.buccal": "Buccal",
    "workspace.other": "Other",
    "workspace.inputSection": "INPUT",
    "workspace.phaseOne": "Phase 1",
    "workspace.choose": "Choose",
    "workspace.artifactId": "Artifact ID",
    "workspace.executionSection": "EXECUTION",
    "workspace.interpretationSection": "INTERPRETATION",
    "workspace.position": "Position",
    "workspace.refAlt": "Ref / Alt",
    "workspace.build": "Build",
    "workspace.review": "Review",
    "workspace.selected": "Selected",
    "workspace.open": "Open",
    "workspace.evidenceSection": "EVIDENCE",
    "workspace.reviewSection": "REVIEW",
    "workspace.decisionHistory": "DECISION HISTORY",
    "workspace.reportSection": "REPORT",
    "workspace.auditSection": "AUDIT & PROVENANCE",
    "workspace.auditLead": "Computational steps, resources, evidence, reviewer actions and report events are persisted to the case history.",
    "workspace.footer": "Scientific results remain subject to configured resources, review, validation scope, and laboratory governance.",
    "workspace.reanalysisTitle": "Reanalysis",
    "workspace.reanalysisLead": "A completed analysis remains immutable. Reanalysis creates a new analysis version and returns through the required review and approval gates.",
    "workspace.reanalysisRequest": "Request reanalysis",
    "workspace.reanalysisNotification": "A resource update may affect a completed case.",
    "workspace.reanalysisAffected": "Earliest affected stage",
    "workspace.markRead": "Mark read",
    "reports.validationDisclaimer": "SIRALOOM software validation is distinct from clinical laboratory validation, accreditation, or regulatory authorization. Release remains subject to the laboratory's qualified signatory, policies, and jurisdictional requirements.",
    "nav.resources": "Resources",
    "resources.eyebrow": "Laboratory configuration",
    "resources.title": "Resources & analysis profiles",
    "resources.lead": "Register laboratory-managed scientific resources, review qualification and approval status, and understand which profiles the current workflow supports.",
    "resources.refresh": "Refresh",
    "resources.catalog": "Resource registry",
    "resources.register": "Register a resource",
    "resources.registerHelp": "New laboratory resources enter as candidates. Registration does not authorize execution.",
    "resources.name": "Resource name",
    "resources.provider": "Provider / engine",
    "resources.type": "Resource type",
    "resources.version": "Exact version / release",
    "resources.build": "Reference build",
    "resources.accessMethod": "Access method",
    "resources.location": "Runtime location or endpoint",
    "resources.checksum": "SHA-256 checksum (if applicable)",
    "resources.license": "License / terms summary",
    "resources.populationDefinition": "Population definition (optional)",
    "resources.metadata": "Metadata JSON",
    "resources.registerCandidate": "Register candidate",
    "resources.pendingApprovals": "Pending resource approvals",
    "resources.noResources": "No resources match the current registry filter.",
    "resources.noApprovals": "No pending resource approvals.",
    "resources.status": "Status",
    "resources.actions": "Actions",
    "resources.qualify": "Run qualification",
    "resources.requestApproval": "Request approval",
    "resources.qualificationVersion": "Qualification protocol version",
    "resources.activate": "Activate after approval",
    "resources.approve": "Approve",
    "resources.reject": "Reject",
    "resources.defer": "Defer",
    "resources.reason": "Decision reason",
    "resources.reasonRequired": "A reason is required for approval decisions.",
    "resources.metadataInvalid": "Metadata must be valid JSON.",
    "resources.registered": "Resource candidate registered.",
    "resources.qualificationResult": "Qualification result",
    "resources.qualificationBlocked": "Qualification did not pass. Review the returned blockers; do not bypass them.",
    "resources.approvalRequested": "Approval request created.",
    "resources.approvalDecided": "Approval decision recorded.",
    "resources.activated": "Resource activation requested.",
    "resources.apiUnavailable": "The resource API could not be reached.",
    "resources.lifecycleNote": "Lifecycle: register → stage and verify → qualify → request lab approval → approve → activate → bind into the intended analysis profile.",
    "resources.stagingGap": "Public HTTPS releases can be staged only when the lab has allowlisted the publisher and supplied the release SHA-256 and expected size. Storage is checked before queueing; qualification and lab approval are still required before execution.",
    "resources.profiles": "Built-in analysis profiles",
    "resources.profileHelp": "These are the profile identifiers present in this backend build. A profile defines required capabilities; it does not register or approve resources.",
    "resources.requiredCapabilities": "Required capabilities",
    "resources.accessPolicy": "Lab resource policy",
    "resources.candidateOnly": "Candidate only",
    "resources.organization": "Organization",
    "resources.sourceExecutionMetadata": "Source and execution metadata",
    "resources.sourceExecutionHelp": "Provide publisher/source and runtime execution contracts in metadata JSON. Use exact release identities, URLs, access policy, and toolchain configuration; do not paste secrets.",
    "resources.loadError": "Unable to load resource data.",
    "resources.operationFailed": "Resource operation failed.",
    "resources.providerFailures": "Scientific provider discovery failures",
    "resources.providerFailureRecords": "provider failure records",
    "resources.providerFailuresHelp": "Recent scheduled discovery failures are shown from the immutable audit trail. Exception messages are omitted.",
    "resources.loadingProviderFailures": "Loading provider failure history…",
    "resources.providerFailuresLoadError": "Unable to load provider failure history.",
    "resources.noProviderFailures": "No provider failures are recorded.",
    "resources.failureType": "Failure type",
    "resources.failureTime": "Recorded at",
    "resources.auditHash": "Audit event hash",
    "workspace.gateRequired": "Workflow steps awaiting human action",
    "workspace.resolveGate": "Resolve workflow gate",
    "workspace.gateDecision": "Decision",
    "workspace.gateAccept": "Accept and continue",
    "workspace.gateOverride": "Override with documented rationale",
    "workspace.gateMoreEvidence": "Request more evidence",
    "workspace.gateRetry": "Reject and retry",
    "workspace.gateReason": "Reason (required)",
    "workspace.gateInputsChanged": "I changed the input, clinical context, or governed resource before retrying",
    "workspace.gateSubmit": "Record decision",
    "workspace.gateResolved": "Gate decision recorded. Workflow state refreshed.",
    "workspace.gateRetryNeedsChange": "Before retrying, document a real input, clinical-context, or resource change.",
    "workspace.analysisProfile": "Analysis profile",
    "workspace.toolchainProfile": "Scientific execution profile",
    "workspace.toolchainUnavailable": "Unable to load deployment profiles · the configured default will be used",
    "workspace.toolchainDefault": "Deployment default",
    "workspace.assayProfile": "Laboratory assay QC profile",
    "workspace.noClinicalAssay": "No assay selected · analytical evaluation only",
    "workspace.assayQcGateNotice": "Clinical report generation and sign-out require an active assay profile and a reviewed PASS QC assessment.",
    "workspace.preflightTitle": "Resource preflight",
    "workspace.preflightBlocked": "Blocked before dispatch",
    "workspace.preflightReady": "Resource plan ready",
    "workspace.preflightDetails": "Inspect stage readiness and selected resources",
    "workspace.preflightIssues": "Resource issues",
    "workspace.preflightNoIssues": "No resource issues were returned by preflight.",
    "workspace.profileWes38": "Standard WES · GRCh38",
    "workspace.profileWgs38": "Standard WGS · GRCh38",
    "workspace.profileWes37": "Standard WES · GRCh37",
    "workspace.files": "Case files",
    "workspace.filesLead": "Input files and generated artifacts are listed here with their recorded build, validation status, size, and SHA-256.",
    "workspace.refreshFiles": "Refresh files",
    "workspace.noFiles": "No files are registered for this case yet.",
    "workspace.downloadArtifact": "Download",
    "workspace.size": "Size",
    "workspace.sha256": "SHA-256",
    "workspace.validationStatus": "Validation",
    "workspace.createdAt": "Created",
    "resources.stagingReady": "Storage preflight passed; release is ready to stage.",
    "resources.stageRelease": "Stage release",
    "resources.globalDiscovery": "Global discovery",
    "resources.globalDiscoveryDetails": "Inspect release source and governance",
    "resources.globalDiscoveryNotice": "This release was discovered centrally. It is not approved or executable for this lab. Review publisher, license/terms, checksum evidence, and provider-specific staging support before registering a lab-owned version. Do not mark evidence verified unless it has been independently established.",
    "resources.prepareStaging": "Prepare and check storage",
    "resources.executeStaging": "Download and verify",
    "resources.stagingRecords": "Staging attempts",
    "resources.sourceUrl": "Source URL or lab-mounted file path",
    "resources.expectedSize": "Expected size (bytes)",
    "resources.expectedSha256": "Expected SHA-256",
    "resources.storageAvailable": "Free storage",
    "resources.storageRequired": "Required storage",
    "resources.allowedHosts": "Approved publisher hosts",
    "resources.remoteStagingDisabled": "Remote staging is disabled until the lab configures approved publisher hosts.",
    "resources.noStagingRecords": "No staging attempts for this resource version.",
    "resources.stagingQueued": "Staging task queued. This page will refresh status while it runs.",
    "resources.stagingRunning": "Staging is running",
    "resources.stagingCompleted": "Staging and integrity verification completed",
    "resources.stagingBlocked": "Staging is blocked. Review the preflight or integrity error.",
    "resources.stagingError": "Staging error",
    "resources.resourceCacheRoot": "Resource cache",
    "resources.retryStaging": "Retry staging",
    "resources.stagingPolicy": "Remote staging is limited to approved public HTTPS releases. Authenticated or licensed resources require a provider-specific adapter.",
    "resources.observedSize": "Observed size",
    "resources.observedSha256": "Observed SHA-256",
    "workspace.capacityPreflight": "Storage capacity preflight",
    "workspace.capacityEstimate": "Estimated capacity needed",
    "workspace.capacityNotConfigured": "Capacity preflight is not configured. Configure it for a laboratory deployment.",
    "workspace.capacityReservationNotProvided": "This is a point-in-time estimate, not a storage reservation; concurrent work can consume space.",
    "workspace.availableStorage": "Available",
    "workspace.totalStorage": "Total",
    "workspace.storageCapacityIssue": "Capacity issue",
    "resources.storageCapacity": "Deployment storage capacity",
    "resources.uploadLimit": "Configured upload limit",
    "resources.capacityPreflightEnabled": "Analysis capacity preflight enabled",
    "resources.capacityPreflightDisabled": "Analysis capacity preflight is disabled",
    "resources.totalStorage": "Total",
    "resources.usedStorage": "Used",
    "resources.freeStorage": "Free",
    "resources.storageWritable": "Writable",
  },
  ar: {
    "review.pending": "قيد الانتظار",
    "review.inReview": "قيد المراجعة",
    "review.moreEvidence": "مزيد من الأدلة",
    "review.approved": "معتمد",
    "review.pathogenic": "مُمرض",
    "review.likelyPathogenic": "مرجح الإمراضية",
    "review.vus": "متغير غير محدد الأهمية",
    "review.likelyBenign": "مرجح الحميدة",
    "review.benign": "حميد",
    "review.report": "إبلاغ",
    "review.reviewDisposition": "مراجعة",
    "review.doNotReport": "عدم الإبلاغ",
    "review.notDetermined": "غير محدد",
    "review.all": "الكل",
    "review.loading": "جارٍ التحميل…",
    "review.refreshQueue": "تحديث قائمة المراجعة السريرية",
    "review.visibleVariants": "متغيرات ظاهرة",
    "review.totalVariants": "الإجمالي",
    "review.queuePagination": "صفحات قائمة المراجعة",
    "review.of": "من",
    "review.previousPage": "الصفحة السابقة",
    "review.nextPage": "الصفحة التالية",
    "review.evidenceCount": "أدلة",
    "review.criteriaCount": "معايير",
    "review.populationCount": "سكان",
    "review.noAnalysisFirst": "أدخل معرّف تحليل أو افتح تحليلًا مكتملًا أولًا.",
    "review.loadQueueFailed": "تعذر تحميل قائمة المراجعة.",
    "review.loadClinicalFailed": "تعذر تحميل التفسير السريري.",
    "review.resolveCaseFailed": "تعذر تحديد الحالة المحددة.",
    "review.startMessage": "بدأت المراجعة البشرية.",
    "review.pedigreeMemberAdded": "تمت إضافة فرد إلى شجرة النسب.",
    "review.pedigreeRelationshipAdded": "تمت إضافة علاقة النسب.",
    "review.segregationRecorded": "تم تسجيل ملاحظة الانفصال الوراثي.",
    "review.inheritanceRecorded": "تم تسجيل تقييم نمط الوراثة كسياق للمراجعة؛ ولم تُسند قوة ACMG تلقائيًا.",
    "review.phenotypeAdded": "تمت إضافة ملاحظة النمط الظاهري إلى سياق الحالة.",
    "review.confirmationVersioned": "تم إنشاء إصدار لسجل التأكيد.",
    "review.followupRecorded": "تم تسجيل خطة المتابعة.",
    "review.secondaryVersioned": "تم إنشاء إصدار لقرار النتائج الثانوية.",
    "cases.backDashboard": "العودة إلى لوحة المعلومات",
    "cases.caseIdentifier": "معرّف الحالة",
    "cases.clinicalIndication": "الاستطباب السريري",
    "cases.phaseOneStep": "الخطوة 01",
    "cases.phaseTwoStep": "الخطوة 02",
    "cases.phaseThreeStep": "الخطوة 03",
    "cases.phaseFourOptionalIndex": "الخطوة 04 · الفهرس اختياري",
    "cases.phaseFiveReady": "الخطوة 05 · فحص الجاهزية",
    "cases.specimenNotSpecified": "النوع غير محدد",
    "cases.specimenCount": "عينة",
    "cases.analysis": "التحليل",
    "cases.noAnalysis": "لا يوجد تحليل بعد",
    "cases.referenceGenome": "الجينوم المرجعي",
    "cases.validationUploadHelp": "يُجرى التحقق على المحتوى المرفوع فعليًا. لا يتم إنشاء بيانات متغيرات وهمية.",
    "cases.supportedFiles": "المدعوم:",
    "cases.originalArtifact": "يتم الاحتفاظ بالملف الأصلي وحساب SHA-256 من المحتوى المرفوع.",
    "cases.indexPairing": "الاقتران المتوقع:",
    "cases.indexExtension": ".tbi أو .csi",
    "cases.readyCheckHelp": "أكد اتساق الحالة داخليًا قبل بدء التحليل العلمي.",
    "cases.readyDetailText": "اجتاز ملف VCF الأساسي التحقق البنيوي وله إصدار جينوم مرجعي محدد. يمكنك المتابعة إلى سير عمل المتغيرات الحالي.",
    "cases.invalidPrimaryText": "ملف المتغير الأساسي غير صالح. عالج فشل التحقق قبل بدء التحليل.",
    "reports.loading": "جارٍ التحميل…",
    "reports.refresh": "تحديث",
    "reports.finalized": "نهائي",
    "reports.reviewRequired": "تتطلب المراجعة",
    "reports.decisions": "قرارات",
    "reports.reportable": "قابلة للإبلاغ",
    "reports.selectedDecision": "القرار المحدد",
    "reports.selectDecision": "حدد قرارًا",
    "reports.versionLabel": "الإصدار",
    "reports.supersedes": "يحل محل",
    "reports.downloadFailed": "فشل التنزيل",
    "reports.messageLoadCase": "تعذر تحديد الحالة المحددة.",
    "reports.messageAnalysisRequired": "أدخل معرّف تحليل أو افتح تحليلًا أولًا.",
    "reports.messageLoad": "تعذر تحميل مساحة إعداد التقارير.",
    "reports.messageEvaluate": "تم تقييم مقترحات قابلية الإبلاغ. ولا تزال القرارات النهائية تتطلب مراجعة بشرية مخولة.",
    "reports.messageReason": "سبب مراجعة قابلية الإبلاغ مطلوب.",
    "reports.messageFinalized": "تم اعتماد قرار قابلية الإبلاغ وتسجيله في سجل التدقيق.",
    "reports.messageGenerate": "تم إنشاء أثر تقرير غير قابل للتغيير كمسودة.",
    "reports.messageFinalize": "تم تسجيل اعتماد التقرير والتوقيع النهائي. يحل التقرير النهائي الأحدث محل الإصدار النهائي السابق.",
    "reports.messageSignoutReason": "استخدم حقل سبب المراجعة لتوقيع التقرير.",
    "reports.messageErrorEvaluate": "تعذر تقييم قابلية الإبلاغ.",
    "reports.messageErrorGenerate": "تعذر إنشاء التقرير.",
    "reports.messageErrorFinalize": "فشل اعتماد التقرير النهائي.",
    "reports.messageRefreshFailed": "نجح الإجراء، لكن تعذر تحميل الحالة الأحدث. حدّث الصفحة للتحقق.",
    "cases.refresh": "تحديث الحالات",
    "cases.orgHelp": "تُنشأ الحالة داخل مؤسستك الموثقة. ويحدد الخادم ملكية المؤسسة.",
    "cases.specimenHelp": "يجب ربط ملف المتغير بعينة قبل أن يدخل سير عمل المرحلة 1.",
    "cases.uploadHelp": "المدعوم: ‎.vcf و‎.vcf.gz و‎.vcf.bgz. يُحفظ الأثر الأصلي ويُحسب SHA-256 من المحتوى المرفوع.",
    "cases.validationHelp": "يُجرى التحقق من صحة المحتوى المرفوع فعليًا. لا يتم إنشاء بيانات متغيرات وهمية.",
    "cases.indexHelp": "تُربط الفهارس بملف VCF الأساسي الذي تم التحقق منه. ولا يُعامل ملف الفهرس وحده كمجموعة بيانات متغيرات.",
    "cases.continue": "متابعة",
    "cases.continueIndex": "المتابعة إلى الفهرس",
    "cases.skipIndex": "تخطي الفهرس والمراجعة",
    "cases.openWorkspace": "فتح مساحة المتغيرات",
    "cases.openDossier": "فتح ملف الحالة",
    "cases.dossierTitle": "ملف الحالة",
    "cases.dossierNotFound": "تعذر تحميل هذه الحالة.",
    "cases.dossierNoSpecimens": "لم تُسجّل عينات لهذه الحالة.",
    "cases.dossierNoFiles": "لا توجد ملفات محفوظة لهذه الحالة حتى الآن.",
    "cases.dossierNoAnalyses": "لم تُنشأ تحليلات لهذه الحالة.",
    "cases.dossierStartFromWorkspace": "افتح مساحة العمل لرفع بيانات الإدخال أو متابعة الإعداد.",
    "cases.dossierNoReports": "لا تتوفر تقارير لهذه الحالة حتى الآن.",
    "cases.dossierReportsLead": "تُجمع التقارير حسب التحليل والإصدار، وتظل بصمات التقارير الموقّعة ظاهرة هنا.",
    "cases.dossierSignedHash": "بصمة SHA-256 للتقرير الموقّع",
    "cases.dossierOpenReports": "فتح سير عمل التقرير",
    "cases.dossierProvenanceNote": "يلخص هذا الملف السجلات المرتبطة بالحالة. استخدم سجل التدقيق لفحص سجل الأحداث وتفاصيل مصدر البيانات المحفوظة.",
    "cases.dossierReportsUnavailable": "تعذر تحميل سجلات التقارير",
    "cases.dossierLargeDownloadRequiresStreaming": "يتجاوز حجم الملف 512 ميبيبايت. استخدم متصفحًا يدعم الحفظ المباشر إلى القرص لتجنب تحميل الملف كاملًا في الذاكرة.",
    "cases.dossierDownloadComplete": "اكتمل التنزيل.",
    "workspace.updatedAt": "آخر تحديث",
    "workspace.downloading": "جارٍ تجهيز التنزيل…",
    "cases.readyHelp": "تأكد من اتساق الحالة داخليًا قبل بدء التحليل العلمي.",
    "cases.readyDetail": "اجتاز ملف VCF الأساسي التحقق البنيوي وله بناء جينومي محدد. يمكنك المتابعة إلى سير عمل المتغيرات الحالي.",
    "cases.invalidPrimary": "أثر المتغير الأساسي غير صالح. عالج فشل التحقق قبل بدء التحليل.",
    "cases.chooseVcf": "اختر ملف VCF / VCF.GZ / VCF.BGZ",
    "cases.chooseIndex": "اختر ‎.tbi أو ‎.csi",
    "cases.expectedPairing": "الاقتران المتوقع: ",
    "cases.validationPassed": "اجتاز ملف VCF الأساسي التحقق البنيوي وله بناء جينومي محدد. يمكنك المتابعة إلى سير عمل المتغيرات الحالي.",
    "cases.eyebrow": "SIRALOOM VARIANT · إدخال الحالة",
    "cases.title": "حالة جينومية جديدة",
    "cases.lead": "أنشئ حالة وسجّل عينتها وتحقق من ملف VCF قبل التحليل.",
    "cases.back": "العودة إلى لوحة المعلومات",
    "cases.registry": "سجل الحالات",
    "cases.existing": "الحالات الحالية",
    "cases.registryHelp": "اختر حالة منشأة مسبقًا لمتابعة سير عملها المحفوظ.",
    "cases.none": "لم يتم العثور على حالات",
    "cases.createHelp": "أنشئ حالة أدناه. تُحفظ الحالات على الخادم ضمن مؤسستك.",
    "cases.actionFailed": "تعذر إكمال الإجراء",
    "cases.info": "معلومات الحالة",
    "cases.identifier": "معرّف الحالة",
    "cases.indication": "الداعي السريري",
    "cases.create": "إنشاء الحالة",
    "cases.specimen": "تسجيل العينة",
    "cases.specimenIdentifier": "معرّف العينة",
    "cases.specimenType": "نوع العينة",
    "cases.vcfSampleName": "اسم العينة في ملف VCF",
    "cases.registered": "العينات المسجلة",
    "cases.typeUnspecified": "النوع غير محدد",
    "cases.upload": "رفع مجموعة بيانات المتغيرات",
    "cases.reference": "الجينوم المرجعي",
    "cases.index": "إضافة فهرس tabix/CSI",
    "cases.ready": "مراجعة الإدخال",
    "cases.caseState": "حالة الحالة",
    "cases.readyAnalysis": "جاهز للتحليل",
    "cases.validationDiagnostics": "تشخيصات التحقق",
    "cases.blood": "دم",
    "cases.saliva": "لعاب",
    "cases.buccal": "مسحة شدقية",
    "cases.tissue": "نسيج",
    "cases.other": "أخرى",
    "cases.case": "الحالة",
    "cases.specimenLabel": "العينة",
    "cases.build": "البناء",
    "cases.primaryValidation": "التحقق الأساسي",
    "cases.indexLabel": "الفهرس",
    "cases.validatedSuccessfully": "تم التحقق بنجاح.",
    "cases.validationWarnings": "تحذيرات",
    "cases.sourceOnlyFormatFields": "حقول FORMAT المحفوظة في المصدر فقط",
    "cases.sourceOnlyFormatFieldsPolicy": "تبقى القيم في ملف VCF الأصلي غير القابل للتغيير ولا تُنقل إلى سجلات المتغيرات الصغيرة المُطبَّعة.",
    "cases.failedValidation": "تم تخزينه لكن فشل التحقق منه.",
    "reports.eyebrow": "إصدار التقارير المحكوم",
    "reports.title": "التقارير والاعتماد النهائي",
    "reports.lead": "احسم قابلية الإبلاغ وأنشئ تقارير ذات إصدارات وسجّل الاعتماد المصرح به.",
    "reports.analysisId": "معرّف التحليل",
    "reports.type": "نوع التقرير",
    "reports.clinical": "التفسير السريري",
    "reports.analytical": "تحليل كامل",
    "reports.evaluate": "تقييم قابلية الإبلاغ",
    "reports.generate": "إنشاء مسودة",
    "reports.section": "قابلية الإبلاغ",
    "reports.none": "لا توجد قرارات لقابلية الإبلاغ",
    "reports.help": "قيّم التحليل لإنشاء مقترحات سياسة ذات إصدارات.",
    "reports.human": "المراجعة البشرية لقابلية الإبلاغ",
    "reports.noSelected": "لم يتم تحديد قرار",
    "reports.selectHelp": "اختر سجل قابلية الإبلاغ لمراجعة مبرره واعتماد تصرفه النهائي.",
    "reports.variant": "المتغير",
    "reports.disposition": "التصرف النهائي",
    "reports.reviewVersion": "إصدار المراجعة",
    "reports.policy": "مبررات السياسة",
    "reports.finalDisposition": "التصرف النهائي",
    "reports.rationale": "مبررات المراجع",
    "reports.finalize": "اعتماد قابلية الإبلاغ نهائيًا",
    "reports.versions": "إصدارات التقرير",
    "reports.lineage": "سلسلة نسب التقرير غير القابلة للتغيير",
    "reports.noReports": "لم يتم إنشاء تقارير",
    "reports.reportHelp": "أنشئ مسودة سريرية أو تحليلية بعد توفر التحليل.",
    "reports.pdf": "PDF",
    "reports.signout": "اعتماد / اعتماد نهائي",
    "reports.authorizationChecking": "جارٍ التحقق من صلاحيات المختبر…",
    "reports.authorizationUnavailable": "تعذر تأكيد صلاحياتك. إجراءات التقرير غير متاحة.",
    "reports.writeRoleHelp": "يتطلب تقييم قابلية الإبلاغ وإنشاء المسودة دور كتابة معيّنًا للحالة.",
    "reports.signoutRoleHelp": "يقتصر اعتماد قابلية الإبلاغ والتوقيع النهائي على الموقّعين المصرح لهم في المختبر.",
    "audit.eyebrow": "الحوكمة · التدقيق",
    "audit.title": "التدقيق وسلسلة المصدر",
    "audit.lead": "سجل تاريخ الحالات ضمن المؤسسة مع سير العمل المحفوظ، والأدلة، والمراجع، والتقارير، وأحداث سلسلة المصدر.",
    "audit.open": "فتح مساحة العمل",
    "audit.history": "سجل الحالات",
    "audit.refresh": "تحديث",
    "audit.none": "لا توجد حالات",
    "audit.help": "أنشئ حالة أو حمّلها من صفحة الحالات.",
    "audit.openCases": "فتح الحالات",
    "audit.timeline": "الخط الزمني",
    "audit.eventsNone": "لا توجد أحداث تدقيق",
    "audit.selectHelp": "اختر حالة تحتوي على نشاط محفوظ.",
    "review.eyebrow": "SIRALOOM VARIANT · المراجعة السريرية",
    "review.title": "مساحة التفسير السريري",
    "review.lead": "راجع النمط الظاهري وسياق العائلة وأدلة المتغير والتصنيف وقابلية الإبلاغ لكل حالة.",
    "review.open": "فتح مساحة المتغيرات",
    "review.analysisId": "معرّف التحليل",
    "review.status": "حالة المراجعة",
    "review.classification": "التصنيف",
    "review.reportability": "قابلية الإبلاغ",
    "review.refresh": "تحديث قائمة المراجعة السريرية",
    "review.queue": "قائمة المراجعة السريرية",
    "review.none": "لا توجد متغيرات مرشحة للمراجعة",
    "review.refreshHelp": "شغّل تفسيرًا مكتملًا ثم حدّث القائمة.",
    "review.select": "اختر متغيرًا",
    "review.dossier": "سيظهر ملف المراجعة السريرية هنا.",
    "review.clinicalClassification": "التصنيف السريري",
    "review.build": "البناء",
    "review.noIndication": "لم يتم تسجيل داعٍ سريري.",
    "review.hpo": "النمط الظاهري المرصود وفق HPO",
    "review.hpoNone": "لم تُسجل ملاحظات HPO لهذه الحالة.",
    "review.present": "موجود",
    "review.phenotypeState": "حالة الملاحظة",
    "review.stateAbsent": "غير موجود",
    "review.stateExcluded": "مستبعد بعد التقييم",
    "review.stateUnknown": "غير معروف",
    "review.stateNotAssessed": "لم يتم تقييمه",
    "review.addingHpo": "جارٍ الإضافة…",
    "review.addHpo": "إضافة ملاحظة HPO",
    "review.phenotype": "تطابق النمط الظاهري وعلاقة الجين بالمرض",
    "review.phenotypeMatchStatus": "حالة التداخل وفق الأنطولوجيا",
    "review.phenotypeMatchTerms": "مصطلحات المريض المطابقة لتوصيفات المرض",
    "review.phenotypeMatchUnvalidated": "هذا التداخل بين المصطلحات سياق محدود للمراجعة البشرية. لم يُتحقق من صلاحيته سريرياً ولا يجوز استخدامه وحده للتشخيص أو التصنيف أو اعتماد التقرير.",
    "review.phenotypeMatchNoTerms": "لم تتطابق أي مصطلحات ظاهرية إيجابية للمريض مع توصيفات المرض وفق إصدار الأنطولوجيا المثبت.",
    "review.hpoaAssertions": "تأكيدات HPO للنمط الظاهري المرتبط بالمرض",
    "review.hpoaDisease": "معرّف المرض",
    "review.hpoaNot": "منفي صراحةً (NOT)",
    "review.hpoaReported": "مذكور في المصدر",
    "review.hpoaEvidence": "رمز الدليل",
    "review.hpoaFrequency": "التواتر كما ورد في المصدر",
    "review.hpoaOnset": "بداية الظهور",
    "review.hpoaSex": "السياق الجنسي",
    "review.hpoaReviewOnly": "تُعرض تأكيدات المصدر للمراجعة؛ وهي ليست درجة تشخيصية أو تصنيفًا معتمدًا.",
    "review.hpoaPatientComparison": "سياق النمط الظاهري للمريض والمرض",
    "review.hpoaPatientComparisonMethod": "طريقة المقارنة",
    "review.hpoaOntologyRelease": "إصدار HPO المثبت",
    "review.hpoaPresentVsNot": "تتداخل ملاحظة موجودة لدى المريض مع تأكيد NOT في المصدر",
    "review.hpoaPresentVsZeroFrequency": "تتداخل ملاحظة موجودة لدى المريض مع رصد تواتر صفري في المصدر",
    "review.hpoaPresentVsNotAndFrequency": "تتداخل ملاحظة موجودة لدى المريض مع تأكيد NOT وسياق التواتر",
    "review.hpoaPresentVsHpoExcluded": "تتداخل ملاحظة موجودة لدى المريض مع فئة التواتر المستبعد في HPO (0٪)",
    "review.hpoaPresentVsZeroPercent": "تتداخل ملاحظة موجودة لدى المريض مع تواتر مصدر مقداره 0٪",
    "review.hpoaPresentVsZeroOfN": "تتداخل ملاحظة موجودة لدى المريض مع رصد صفر من N أفراد في مجموعة الدراسة",
    "review.hpoaZeroFrequencyCaveat": "رصد التواتر ليس مثل تأكيد NOT. احتفظ بصيغة التواتر والمقام عند تقييم قوة الدليل.",
    "review.hpoaAbsentVsReported": "تتداخل ملاحظة مصنفة كغائبة مع سمة موصوفة للمرض",
    "review.hpoaPatientTerm": "مصطلح المريض",
    "review.hpoaSourceTerm": "مصطلح المصدر",
    "review.hpoaQualifier": "محدد المصدر",
    "review.hpoaComparisonReviewOnly": "التباينات المحتملة سياق للمراجعة البشرية وليست استنتاجًا تشخيصيًا أو درجة ظاهرية معتمدة أو معيار تصنيف.",
    "review.hpoaContradictoryPatientTerms": "مصطلحات المريض ذات الحالات المسجلة المتعارضة",
    "review.hpoaUnresolvedPatientTerms": "مصطلحات HPO للمريض التي لم يحلها إصدار الأنطولوجيا المثبت",
    "review.hpoaUnresolvedSourceTerms": "مصطلحات HPO المصدر التي لم يحلها إصدار الأنطولوجيا المثبت",
    "review.hpoaNonPhenotypicSkipped": "تأكيدات HPOA غير الظاهرية التي تم تجاوزها",
    "review.provenance": "مصدر المورد والاستعلام",
    "review.resourceId": "معرّف المورد",
    "review.requestDigest": "SHA-256 للطلب",
    "review.responseDigest": "SHA-256 للاستجابة",
    "review.sourceRecord": "سجل المصدر",
    "review.geneDiseaseNone": "لا توجد أدلة سياقية مرفقة لعلاقة الجين بالمرض.",
    "review.inheritance": "الوراثة، شجرة النسب، والتشارك",
    "review.family": "بنية الأسرة",
    "review.familyHelp": "سجّل الأقارب صراحةً بدل دفن بيانات شجرة النسب داخل نص الحالة الحر.",
    "review.familyNone": "لم يتم تسجيل أفراد في شجرة النسب.",
    "review.parentChild": "علاقات الوالد–الطفل",
    "review.relationshipNone": "لم تُسجل علاقات والد–طفل.",
    "review.addRelationship": "إضافة علاقة",
    "review.segregation": "ملاحظات تشارك المتغير",
    "review.segregationNone": "لم تُسجل ملاحظات أسرية خاصة بالمتغير.",
    "review.familyMember": "فرد الأسرة",
    "review.zygosity": "الزيجوتية",
    "review.phase": "الطور",
    "review.phenotypeStatus": "حالة النمط الظاهري",
    "review.recordObservation": "تسجيل الملاحظة",
    "review.inheritanceAssessment": "حالة مراجعة الوراثة",
    "review.inheritanceHelp": "تُسجَّل ملاحظات الأسرة للمراجعة المختصة. لا يحسب سيرالوم توافق الوراثة أو معيار ACMG/ClinGen من هذه المعلومات.",
    "review.assessModels": "تسجيل للمراجعة",
    "review.noModel": "لم يتم تسجيل تقييم للنموذج.",
    "review.context": "سياق المتغير والسكان والجوانب التقنية",
    "review.variant": "المتغير",
    "review.gene": "الجين",
    "review.transcriptSelection": "اختيار النسخة الجينية",
    "review.transcriptConsequences": "تأثيرات النسخ الجينية",
    "review.annotationOptions": "خيارات التعليق الجيني",
    "review.annotationResponseHash": "بصمة SHA-256 لاستجابة التعليق",
    "review.population": "ملاحظات السكان",
    "review.populationNone": "لا توجد ملاحظات سكانية.",
    "review.qc": "ضبط الجودة التقني",
    "review.qcNone": "لم يوفر مزود التعليق الجينومي حقول ضبط جودة على مستوى المتغير.",
    "review.assay": "بوابة الفحص والجودة التقنية",
    "review.assayProfile": "ملف الفحص",
    "review.assayHelp": "عتبات ضبط الجودة خاصة بالمختبر والفحص. يسجل SIRALOOM الملف وسلسلة المصدر ولا يخترع حدودًا سريرية عامة.",
    "review.profile": "الملف",
    "review.version": "الإصدار",
    "review.qcGate": "بوابة ضبط الجودة",
    "review.qcReassessmentRequired": "تغيّرت ملاحظات ضبط الجودة أو إعدادات الفحص؛ يجب إعادة التقييم قبل اعتماد التقرير.",
    "review.qcObsNone": "لم تُسجل ملاحظات ضبط جودة تقنية لهذا التحليل.",
    "review.qcPolicyRequired": "سجّل القياسات المقدمة من المختبر. يُقيّم الاجتياز وفق ملف الفحص المعيّن فقط؛ وتظل القيم المفقودة غير متاحة.",
    "review.qcMetricName": "اسم مقياس ضبط الجودة",
    "review.qcMetricValue": "قيمة مقياس ضبط الجودة (اتركها فارغة إن لم تتوفر)",
    "review.qcValueUnavailable": "غير متاح",
    "review.qcUnit": "الوحدة",
    "review.qcSourceVersion": "إصدار المصدر أو السياسة",
    "review.qcSourceArtifact": "ملف المصدر (اختياري)",
    "review.qcNoArtifact": "لا يوجد ملف مصدر مرتبط",
    "review.qcSaveObservation": "تسجيل ملاحظة ضبط الجودة",
    "review.qcObservations": "ملاحظات ضبط الجودة التقنية",
    "review.qcReviewerNote": "ملاحظة المراجع",
    "review.qcRuleResults": "نتائج قواعد الفحص",
    "review.qcAssess": "التقييم وفق قواعد الفحص",
    "review.saving": "جارٍ الحفظ…",
    "review.assessing": "جارٍ التقييم…",
    "review.latestAssessment": "أحدث تقييم",
    "review.noAssayProfile": "لا يوجد ملف فحص",
    "review.qcInvalidValue": "أدخل رقمًا صالحًا أو اترك القياس غير متاح.",
    "review.qcObservationSaved": "تم تسجيل ملاحظة ضبط الجودة.",
    "review.qcAssessmentSaved": "تم تسجيل تقييم ضبط جودة الفحص.",
    "review.qcSaveFailed": "تعذر تسجيل ملاحظة ضبط الجودة.",
    "review.qcAssessFailed": "تعذر تقييم ضبط الجودة التقنية.",
    "review.roleChecking": "جارٍ التحقق من صلاحيات المختبر…",
    "review.permissionsUnavailable": "تعذر تأكيد الصلاحيات. أدوات التعديل غير متاحة.",
    "review.caseWriteRoleHelp": "تتطلب تعديلات الملاحظات والنسب وضبط الجودة والتأكيد والمتابعة دور كتابة معيّنًا للحالة.",
    "review.signatoryRoleHelp": "تتطلب قرارات النتائج الثانوية دور موقّع مختبري مخول.",
    "review.evidence": "ClinVar / ClinGen / الأدبيات / الوظائف",
    "review.evidenceNone": "لا توجد أدلة سياقية أدبية أو وظيفية/حسابية مرفقة بهذا المتغير.",
    "review.acmg": "التقييم البشري لـ ACMG / ClinGen",
    "review.linkEvidence": "ربط الأدلة الداعمة/المتعارضة",
    "review.selectStrength": "اختر قوة المعيار",
    "review.strengthRequired": "اختر قوة المعيار صراحةً قبل قبوله أو تعديله.",
    "review.evidenceRequired": "اربط سجل دليل محفوظًا واحدًا على الأقل قبل قبول هذا المعيار أو تعديله.",
    "review.accept": "قبول",
    "review.modify": "تعديل",
    "review.reject": "رفض",
    "review.criteriaNone": "لم يتم حفظ معايير ACMG.",
    "review.relevance": "الصلة السريرية، التأكيد، والمتابعة",
    "review.reportabilityNone": "لم يتم إنشاء قرار لقابلية الإبلاغ.",
    "review.confirmation": "التأكيد بوسيلة مستقلة",
    "review.confirmationHelp": "يسجل المراجع قرار التأكيد وفق سياسة المختبر. يمنع التأكيد المطلوب إصدار التقرير حتى يكتمل أو يُعفَ منه صراحةً مع توثيق المبرر.",
    "review.confirmationReviewRoleHelp": "يمكن للمراجعين السريريين المعينين فقط اعتماد اكتمال التأكيد أو الإعفاء منه أو تقرير عدم الحاجة إليه.",
    "review.confirmationRequired": "التأكيد مطلوب",
    "review.saveConfirmation": "حفظ التأكيد",
    "review.followup": "خطة المتابعة",
    "review.followupNone": "لم تُسجل إجراءات متابعة خاصة بالمتغير.",
    "review.addFollowup": "إضافة متابعة",
    "review.secondary": "حوكمة النتائج الثانوية",
    "review.secondaryHelp": "النتائج الثانوية سير عمل منفصل تحكمه السياسة. لا يطبق SIRALOOM قائمة جينات ضمنيًا ولا يعامل النتائج الثانوية كقابلية إبلاغ تشخيصية أساسية.",
    "review.current": "الحالي",
    "review.saveDecision": "حفظ القرار",
    "review.signout": "بوابة الاعتماد النهائي وسجل التدقيق",
    "review.signoutHelp": "يبقى الاعتماد إجراء حوكمة بشريًا. ويخضع اعتماد التقرير النهائي بشكل منفصل للتصنيفات النهائية وقرارات قابلية الإبلاغ النهائية.",
    "review.start": "بدء المراجعة",
    "review.approve": "اعتماد التصنيف",
    "review.more": "طلب مزيد من الأدلة",
    "review.actionsNone": "لا توجد إجراءات للمراجع بعد.",
    "cases.identifierPlaceholder": "مثال: SRL-2026-0001",
    "cases.indicationPlaceholder": "السؤال السريري أو الداعي ذي الصلة بهذا التحليل",
    "cases.specimenPlaceholder": "مثال: SP-0001",
    "cases.refreshing": "جارٍ التحديث…",
    "cases.creating": "جارٍ الإنشاء…",
    "cases.registering": "جارٍ التسجيل…",
    "review.analysisPlaceholder": "معرّف UUID للتحليل",
    "review.hpoLabelPlaceholder": "تسمية النمط الظاهري اختيارية",
    "review.memberPlaceholder": "معرّف الفرد، مثال: FATHER",
    "review.linkSpecimen": "ربط بعينة الحالة (اختياري)",
    "review.genotypePlaceholder": "النمط الجيني، مثال: 0/1 أو 1/1 أو 0/0",
    "review.inheritancePlaceholder": "ملاحظة اختيارية للمراجع حول تفسير الوراثة",
    "review.rationalePlaceholder": "مبررات المراجع",
    "review.methodPlaceholder": "الطريقة، مثال: Sanger",
    "review.resultPlaceholder": "النتيجة، مثال: CONFIRMED",
    "review.laboratoryPlaceholder": "المختبر",
    "review.accessionPlaceholder": "رقم الإيداع / معرّف الحالة",
    "review.performedAtPlaceholder": "تاريخ ووقت إجراء التأكيد",
    "review.confirmationNotesPlaceholder": "ملاحظات التأكيد",
    "review.followActionPlaceholder": "الإجراء، مثال: الاستشارة الوراثية",
    "review.followNotesPlaceholder": "ملاحظات المتابعة / النتيجة",
    "review.policyNamePlaceholder": "اسم السياسة",
    "review.policyVersionPlaceholder": "إصدار السياسة",
    "review.policyRationalePlaceholder": "مبررات خاصة بالسياسة",
    "review.signoutPlaceholder": "وثّق مبررات اعتماد التصنيف أو طلب مزيد من الأدلة.",
    "reports.rationalePlaceholder": "وثّق الأساس المختبري لقرار قابلية الإبلاغ النهائي.",
    "app.workspace": "مساحة العمل السريرية",
    "app.governance": "المراجعة والحوكمة",
    "nav.dashboard": "نظرة عامة",
    "nav.operations": "العمليات",
    "nav.cases": "الحالات",
    "nav.variantWorkspace": "مساحة عمل المتغيرات",
    "nav.reviewQueue": "قائمة المراجعة",
    "nav.reports": "التقارير",
    "nav.audit": "التدقيق وسلسلة المصدر",
    "nav.settings": "إعدادات مساحة العمل",
    "nav.signOut": "تسجيل الخروج",
    "nav.signOutFailed": "تعذر تسجيل الخروج. يرجى المحاولة مرة أخرى.",
    "language.label": "اللغة",
    "language.english": "الإنجليزية",
    "language.arabic": "العربية",
    "language.bilingual": "ثنائي اللغة",
    "session.checking": "جارٍ التحقق من الجلسة الآمنة…",
    "session.unavailable": "يتعذر على SIRALOOM التحقق من صلاحية وصولك إلى المختبر حالياً. ستظل بيانات الحالات المحمية مخفية حتى استعادة الاتصال.",
    "session.retry": "إعادة التحقق من الصلاحية",
    "development.notice": "وضع التطوير: إعدادات Firebase للعميل غير موجودة. يتطلب الإنتاج مصادقة Firebase وتوفير العضوية على الخادم.",
    "dashboard.eyebrow": "لوحة المعلومات",
    "dashboard.title": "مساحة عمل المختبر",
    "dashboard.lead": "افتح حالة أو تابع تحليلًا أو أنجز مهمة المراجعة التالية.",
    "dashboard.operationalView": "نظرة تشغيلية",
    "dashboard.totalCases": "الحالات",
    "dashboard.totalCasesHint": "الحالات المتاحة لمؤسستك",
    "dashboard.activeAnalyses": "التحليلات النشطة",
    "dashboard.activeAnalysesHint": "قيد الانتظار أو التنفيذ أو الحظر أو المراجعة",
    "dashboard.needsAttention": "تحتاج إلى متابعة",
    "dashboard.needsAttentionHint": "تحليلات محظورة أو فاشلة أو تتطلب مراجعة",
    "dashboard.unreadNotifications": "الإشعارات غير المقروءة",
    "dashboard.unreadNotificationsHint": "إشعارات الموارد وإعادة التحليل",
    "dashboard.worklist": "قائمة العمل",
    "dashboard.recentCases": "الحالات الأخيرة",
    "dashboard.recentCasesHint": "افتح ملف الحالة لفحص الملفات والتحليلات والتقارير والسجل.",
    "dashboard.viewAllCases": "عرض جميع الحالات",
    "dashboard.lastUpdated": "آخر تحديث",
    "dashboard.createCase": "إنشاء حالة",
    "dashboard.attention": "المتابعة",
    "dashboard.notifications": "الإشعارات",
    "dashboard.unread": "غير مقروء",
    "dashboard.noNotifications": "لا توجد إشعارات متاحة.",
    "dashboard.openNotification": "فتح",
    "dashboard.markRead": "تحديد كمقروء",
    "dashboard.notificationsPreviewLimit": "يتم عرض أحدث ثمانية إشعارات. افتح الحالة ذات الصلة أو صفحة الموارد للتفاصيل.",
    "dashboard.infrastructure": "البنية التحتية",
    "dashboard.capacityUnavailable": "بيانات التخزين غير متاحة",
    "dashboard.capacityUnavailableHint": "تحقق من صحة النشر وإعدادات التخزين. لا يتم تقدير السعة عند غياب المقاييس من واجهة البرمجة.",
    "dashboard.storageNotWritable": "غير قابل للكتابة",
    "dashboard.caseDataUnavailable": "قائمة الحالات غير متاحة",
    "dashboard.notificationDataUnavailable": "الإشعارات غير متاحة",
    "dashboard.actionFailed": "فشل الإجراء",
    "dashboard.cases.title": "الحالات",
    "dashboard.cases.body": "استقبال متمحور حول الحالة وسجل التحليل الطولي.",
    "dashboard.cases.link": "فتح الحالات ←",
    "dashboard.variant.title": "خدمة المتغيرات",
    "dashboard.variant.body": "مساحة العمل الحالية للتحليل والمراجعة والتقارير والتدقيق.",
    "dashboard.variant.link": "فتح مساحة العمل ←",
    "dashboard.review.title": "المراجعة السريرية",
    "dashboard.review.body": "قائمة انتظار لتفسير المتغيرات مرتبة حسب الأولوية مع مراجعة ACMG المرتبطة بالأدلة وقرارات ذات إصدارات.",
    "dashboard.review.link": "فتح قائمة المراجعة ←",
    "settings.eyebrow": "الحوكمة · الإعدادات",
    "settings.title": "الإعدادات",
    "settings.lead": "أدر صلاحيات المؤسسة وافحص اتصال الخدمة النشط.",
    "settings.identity": "الهوية",
    "settings.currentSession": "الجلسة الحالية",
    "settings.email": "البريد الإلكتروني",
    "settings.role": "الدور",
    "settings.userId": "معرّف المستخدم",
    "settings.organization": "المؤسسة",
    "settings.entitlement": "الاستحقاق",
    "settings.loadingSession": "جارٍ تحميل الجلسة الموثقة…",
    "settings.service": "الخدمة",
    "settings.backendConnection": "اتصال الخادم",
    "settings.api": "واجهة API",
    "settings.health": "الحالة",
    "settings.serverControlled": "تبقى الموارد العلمية وإعدادات سير العمل تحت تحكم الخادم. لا تعرض هذه الصفحة إعدادات آمنة قابلة للتجاوز من العميل.",
    "settings.activeContext": "السياق النشط",
    "settings.browserContext": "سياق سير العمل في المتصفح",
    "settings.caseId": "معرّف الحالة",
    "settings.analysisId": "معرّف التحليل",
    "settings.contextNote": "يؤدي اختيار حالة من سجل الحالات إلى تحديث هذا السياق تلقائياً.",
    "settings.unableToLoad": "تعذر تحميل الإعدادات.",
    "public.about": "عن SIRALOOM",
    "public.services": "الخدمات",
    "public.contact": "اتصل بنا",
    "public.signIn": "تسجيل الدخول",
    "public.startTrial": "ابدأ التجربة المجانية",
    "public.privacy": "الخصوصية",
    "public.terms": "الشروط",
    "public.brand.tagline": "تحويل التعقيد إلى ترابط متماسك.",
    "public.home.eyebrow": "منصة جينومية",
    "public.home.title": "منصة مترابطة للعمل الجينومي في المختبرات.",
    "public.home.lead": "برمجيات تتمحور حول الحالة للتحليل الجينومي ومراجعة الأدلة وإعداد التقارير وإعادة التحليل المنضبطة.",
    "public.home.platform.eyebrow": "منصة SIRALOOM",
    "public.home.platform.title": "مصممة لجمع العمل الجينومي في صورة متماسكة.",
    "public.home.platform.body": "منصة تتمحور حول الحالة لاستقبال ملفات VCF وتنسيق التحليل وتفسير المتغيرات والمراجعة البشرية وإعداد التقارير وإعادة التحليل.",
    "public.home.lifecycle.eyebrow": "دورة العمل",
    "public.home.lifecycle.title": "من الحالة إلى إعادة التحليل.",
    "public.home.lifecycle.body": "سجل مستمر يحمل الحالة عبر التحليل والتفسير والمراجعة وإعداد التقارير، ثم يعيدها إلى إعادة التحليل مع تغير المعرفة والسياق السريري.",
    "public.home.lifecycle.steps": "الحالة · التحليل · التعليق الجينومي · الأدلة · التصنيف · المراجعة · التقرير · إعادة التحليل",
    "public.home.product.eyebrow": "المنتج الأول",
    "public.home.product.title": "SIRALOOM Variant",
    "public.home.product.body": "أدر دورة المتغير من استقبال الحالة والتطبيع إلى التعليق الجينومي والأدلة والتصنيف والمراجعة وإعداد التقارير وإعادة التحليل.",
    "public.home.traceable.title": "قابل للتتبع منذ التصميم",
    "public.home.traceable.body": "تحافظ القطع والأدلة والقرارات والموارد والتقارير على سجلها التاريخي.",
    "public.home.review.title": "مصمم للمراجعة",
    "public.home.review.body": "تبقى الملاحظات الحاسوبية منفصلة عن التفسير السريري.",
    "public.home.extend.title": "مصمم للتوسع",
    "public.home.extend.body": "SIRALOOM Variant هو المنتج الأول على منصة مصممة للتوسع إلى ما هو أبعد من سير عمل أو نمط واحد.",
    "public.about.eyebrow": "عن SIRALOOM",
    "public.about.title": "بنية تحتية لتفسير جينومي مدروس.",
    "public.about.lead": "ننشئ منصة قابلة للتوسع للمختبرات التي تحتاج إلى التتبع العلمي والأدلة المترابطة وسير العمل المستمر من استقبال الحالة حتى إعداد التقرير.",
    "public.about.core.title": "نواة المنصة أولاً",
    "public.about.core.body": "الهوية والحالات والقطع وحالة سير العمل والأدلة والمراجعة والتقارير والتدقيق هي أسس مشتركة للخدمات العلمية الحالية والمستقبلية.",
    "public.about.review.title": "تبقى المراجعة البشرية محورية",
    "public.about.review.body": "تدعم SIRALOOM الخبراء بسياق حاسوبي شفاف. ولا تحل محل الحكم السريري ولا تدعي الاعتماد السريري.",
    "public.services.eyebrow": "الخدمات",
    "public.services.title": "خدمات علمية على منصة مختبرية مشتركة.",
    "public.services.variant.eyebrow": "الخدمة 01",
    "public.services.variant.title": "SIRALOOM Variant",
    "public.services.variant.body": "سير عمل لتفسير VCF يشمل التحقق والتطبيع ودمج الأدلة والتقييم المتوافق مع ACMG والمراجعة والتقارير والتتبع.",
    "public.services.variant.link": "عرض الخدمة ←",
    "public.services.future": "قد تشمل الخدمات المستقبلية CNV وSV وRNA والتحليل الجسدي وعلم الصيدلة الجيني والنمط الظاهري وإعادة التحليل عبر نواة المنصة نفسها.",
    "public.variant.eyebrow": "SIRALOOM VARIANT",
    "public.variant.title": "من استقبال VCF إلى تفسير قابل للمراجعة والتدقيق.",
    "public.variant.lead": "خدمة متمحورة حول الحالة مصممة للحفاظ على المدخلات الأصلية وسياق سير العمل ومصدر الموارد وقرارات المراجعين وسجل التقارير.",
    "public.variant.case": "الحالة",
    "public.variant.validate": "التحقق",
    "public.variant.normalize": "التطبيع",
    "public.variant.evidence": "الأدلة",
    "public.variant.review": "المراجعة",
    "public.variant.report": "التقرير",
    "public.variant.note": "تبقى الموارد الخارجية والمخرجات العلمية معتمدة على الإعداد وتتطلب تحقق المختبر للاستخدام المقصود.",
    "public.variant.create": "إنشاء حساب",
    "public.contact.eyebrow": "اتصل بنا",
    "public.contact.title": "تحدث مع فريق SIRALOOM.",
    "public.contact.lead": "لاستفسارات المنصة وسير عمل المختبر والتنفيذ، تواصل مع ممثل SIRALOOM.",
    "public.contact.note": "خدمة استقبال الاتصالات غير مهيأة في هذه البيئة؛ ولا يتم جمع أي إرساليات من النماذج هنا.",
    "public.privacy.eyebrow": "الخصوصية",
    "public.privacy.title": "مبادئ الخصوصية",
    "public.privacy.body": "صُممت SIRALOOM بحيث يكون الوصول إلى بيانات المختبر محصوراً بالمستأجر وخاضعاً للتفويض الموثق. وتتحمل المؤسسات الناشرة مسؤولية إعداد الوصول والاحتفاظ والالتزامات التنظيمية المناسبة لاستخدامها.",
    "public.terms.eyebrow": "الشروط",
    "public.terms.title": "استخدام SIRALOOM",
    "public.terms.body": "SIRALOOM منصة لسير العمل الجينومي ودعم القرار. ولا يمثل هذا البرنامج نفسه على أنه مُتحقق سريرياً أو معتمد أو بديلاً عن المراجعة المهنية المؤهلة.",
    "public.pricing": "الأسعار",
    "public.platform.eyebrow": "منصة SIRALOOM",
    "public.platform.title": "أساس مترابط واحد للعمل المحيط بالتفسير الجينومي.",
    "public.platform.lead": "تنظم SIRALOOM السجل التشغيلي والعلمي حول الحالة، مع انتقال حالة سير العمل والقطع والأدلة والمراجعة وإعداد التقارير وسلسلة المصدر عبر دورة الحياة.",
    "public.platform.caseTitle": "متمحورة حول الحالة",
    "public.platform.caseBody": "تبقى الحالة هي المحور للعينات والتحليلات والقطع والأدلة وإجراءات المراجعة والتقارير وإعادة التحليل اللاحق.",
    "public.platform.workflowTitle": "واعية بسير العمل",
    "public.platform.workflowBody": "يتم تمثيل التحقق والتطبيع والتعليق الجينومي والسياق السكاني والأدلة والتصنيف والمراجعة وإعداد التقارير كمراحل منضبطة بدلاً من شاشات منفصلة.",
    "public.platform.governanceTitle": "قابلة للمراجعة والتتبع",
    "public.platform.governanceBody": "تُحفظ الإجراءات الحاسوبية والبشرية المهمة ضمن سجل الحالة بحيث يمكن إعادة بناء حالة التفسير.",
    "public.pricing.eyebrow": "الأسعار",
    "public.pricing.title": "اختر نموذج SIRALOOM الذي يناسب مختبرك.",
    "public.pricing.lead": "تُبنى أسعار SIRALOOM حول طريقة تقييم المختبر للمنصة وتشغيلها ونشرها. ويتم تقديم الشروط التجارية الدقيقة وفق نموذج النشر المختار.",
    "public.pricing.trialTitle": "التجربة المجانية",
    "public.pricing.trialBody": "قيّم سير عمل SIRALOOM من خلال مساحة تجربة قبل الانتقال إلى نشر مختبري.",
    "public.pricing.trialCta": "ابدأ التجربة المجانية",
    "public.pricing.labTitle": "المختبر",
    "public.pricing.labBody": "للمختبرات التي تنتقل من التقييم إلى سير عمل تشغيلي لتفسير المتغيرات مع وصول مؤسسي وعمل منضبط على الحالات.",
    "public.pricing.labCta": "تحدث معنا",
    "public.pricing.enterpriseTitle": "المؤسسات / النشر المحلي",
    "public.pricing.enterpriseBody": "للمؤسسات التي تتطلب نشراً مؤسسياً أو بنية تحتية محكومة أو نموذج تشغيل محلي.",
    "public.pricing.enterpriseCta": "اتصل بـ SIRALOOM",
    "public.pricing.note": "تعتمد الأسعار وشروط النشر على نموذج الخدمة المختار ومتطلبات البنية التحتية ونطاق المؤسسة.",
    "auth.local.body": "سجّل الدخول بالحساب الذي أنشأه لك مسؤول المختبر على نظام SIRALOOM هذا.",
    "auth.local.help": "هل نسيت كلمة المرور أو تم قفل حسابك؟ تواصل مع مسؤول SIRALOOM.",
    "auth.oidc.body": "يستخدم نظام SIRALOOM هذا تسجيل الدخول الموحّد الخاص بمؤسستك.",
    "auth.oidc.signIn": "تسجيل الدخول عبر مؤسستك",
    "setup.eyebrow": "إعداد النظام",
    "setup.title": "إعداد نظام SIRALOOM",
    "setup.body": "أنشئ مختبرك وأول مسؤول له. هذه الصفحة متاحة مرة واحدة فقط قبل إنشاء أي مختبر.",
    "setup.organization": "اسم المختبر أو المؤسسة",
    "setup.displayName": "اسمك",
    "setup.confirmPassword": "تأكيد كلمة المرور",
    "setup.passwordPolicy": "استخدم {n} أحرف على الأقل تجمع ثلاثة مما يلي: أحرف صغيرة وكبيرة وأرقام ورموز.",
    "setup.passwordMismatch": "كلمتا المرور غير متطابقتين.",
    "setup.failed": "تعذّر إكمال الإعداد.",
    "setup.create": "إنشاء المختبر والمسؤول",
    "setup.completeTitle": "اكتمل الإعداد",
    "setup.completeBody": "يحتوي هذا النظام على مختبر بالفعل. سجّل الدخول أو اطلب دعوة من المسؤول.",
    "invite.local.body": "أدخل البريد الإلكتروني المدعو واختر كلمة مرور لإنشاء حسابك. إذا كان لديك حساب على هذا النظام فأدخل كلمة مروره.",
    "review.pointsTitle": "نقاط أدلة ACMG/AMP",
    "review.pointsTotal": "المجموع",
    "review.pointsPathogenic": "ممرض",
    "review.pointsBenign": "حميد",
    "review.pointsStandalone": "BA1 حميد مستقل",
    "review.pointsScale": "مقياس Tavtigian وآخرون 2020: ممرض ≥10 · محتمل الإمراض 6–9 · غير مؤكد 0–5 · محتمل الحميد −1 إلى −6 · حميد ≤−7",
    "review.ruleSet": "مجموعة القواعد",
    "review.ruleSetBaseline": "ACMG/AMP 2015 + توصيات ClinGen SVI",
    "nav.triage": "فرز المتغيرات",
    "triage.kicker": "تحديد الأولويات",
    "triage.title": "فرز المتغيرات",
    "triage.lead": "التصفية حسب نمط الوراثة والمستويات تحدد ما يُراجع أولاً. الفرز لا يصنف المتغيرات ولا يحذفها من سجل الحالة.",
    "triage.noAnalysis": "اختر تحليلاً في مساحة عمل المتغيرات أولاً.",
    "triage.failed": "تعذر إكمال الفرز.",
    "triage.model": "نمط الوراثة",
    "triage.model.ANY": "أي نمط",
    "triage.model.AUTOSOMAL_DOMINANT": "جسمي سائد",
    "triage.model.AUTOSOMAL_RECESSIVE": "جسمي متنحٍ (بما في ذلك متغاير الزيجوت المركب المحتمل)",
    "triage.model.X_LINKED": "مرتبط بالكروموسوم X",
    "triage.panel": "لوحة الجينات (مفصولة بفواصل؛ فارغ = كل الجينات)",
    "triage.maxAf": "أقصى تكرار في المجتمع",
    "triage.maxAfDefault": "القيمة الافتراضية للمختبر للنمط المحدد",
    "triage.lowImpact": "تضمين المتغيرات منخفضة التأثير (المترادفة، منطقة الربط)",
    "triage.run": "تشغيل الفرز",
    "triage.candidates": "مرشح",
    "triage.analysed": "متغير محلل",
    "triage.basis": "الأساس",
    "triage.threshold": "الحد",
    "triage.col.tier": "المستوى",
    "triage.col.gene": "الجين",
    "triage.col.variant": "المتغير",
    "triage.col.consequence": "العاقبة",
    "triage.col.zygosity": "الزيجوتية",
    "triage.col.frequency": "التكرار",
    "triage.col.clinvar": "ClinVar",
    "triage.col.classification": "التصنيف",
    "triage.col.reasons": "السبب",
    "triage.curate": "مراجعة",
    "nav.panels": "لوحات الجينات",
    "panels.kicker": "نطاق الفحص",
    "nav.specifications": "مواصفات ACMG",
    "specs.kicker": "قواعد التصنيف",
    "specs.title": "مواصفات ClinGen",
    "specs.lead": "تنشر مواصفات ClinGen المستوردة لمجموعات خبراء VCEP عتباتها نصًا. أدخل كل معامل رقمي تستخدمه المعايير الآلية مع اقتباس نص المواصفة حرفيًا (يجب أن يظهر الرقم في الاقتباس) أو الإجراء التشغيلي القياسي للمختبر. يؤدي الحفظ إلى سحب اعتماد الأتمتة حتى يعيد المدير اعتماد المواصفة.",
    "specs.gene": "الجين",
    "specs.filter": "تصفية",
    "specs.status": "الحالة",
    "specs.configured": "مُهيأ",
    "specs.laboratoryDefined": "محدد من المختبر",
    "specs.criterionText": "نص المواصفة",
    "specs.sourceType": "المصدر",
    "specs.fromSpecification": "نص المواصفة (حرفيًا)",
    "specs.fromPolicy": "سياسة المختبر (إجراء تشغيلي قياسي)",
    "specs.quote": "الاقتباس",
    "specs.policyReference": "مرجع الإجراء التشغيلي",
    "specs.reason": "السبب",
    "specs.save": "حفظ التهيئة",
    "specs.saved": "تم حفظ التهيئة؛ يلزم إعادة الاعتماد",
    "specs.reapprove": "اعتماد للأتمتة",
    "specs.reapproveReason": "سبب الاعتماد",
    "specs.reapprovalRequired": "هذه المواصفة غير معتمدة للتقييم الآلي. راجع التهيئة أدناه ثم اعتمدها.",
    "specs.approved": "معتمدة للأتمتة",
    "specs.select": "فتح",
    "specs.none": "لا توجد مواصفات ClinGen مستوردة.",
    "panels.title": "لوحات الجينات",
    "panels.lead": "تحدد لوحات الجينات ذات الإصدارات الجينات التي تُحلل لكل حالة. استوردها من PanelApp (عبر الإنترنت أو من ملف مُصدَّر للمختبرات غير المتصلة) أو أنشئ لوحة خاصة بالمختبر. يستخدم الفرز الجينات الخضراء (بدرجة تشخيصية) من اللوحات المختارة للحالة.",
    "panels.importTitle": "الاستيراد من PanelApp",
    "panels.source": "المصدر",
    "panels.panelId": "معرّف لوحة PanelApp",
    "panels.version": "الإصدار",
    "panels.latest": "الأحدث",
    "panels.offlineFile": "دون اتصال: ملف JSON مُصدَّر من PanelApp (اختياري)",
    "panels.import": "استيراد اللوحة",
    "panels.labTitle": "لوحة المختبر",
    "panels.name": "الاسم",
    "panels.genes": "الجينات",
    "panels.create": "إنشاء اللوحة",
    "panels.library": "مكتبة اللوحات",
    "panels.greenGenes": "جينات خضراء",
    "panels.selected": "مختارة للحالة",
    "panels.useForCase": "استخدام للحالة الحالية",
    "triage.panelOverride": "الجينات (فارغ = جينات اللوحات المختارة لهذه الحالة)",
    "triage.runPrioritisation": "تشغيل ترتيب الأولويات حسب النمط الظاهري (Exomiser)",
    "triage.prioritisationQueued": "تمت جدولة ترتيب الأولويات. شغّل الفرز مرة أخرى عند اكتماله.",
    "triage.prioritisation": "ترتيب الأولويات حسب النمط الظاهري",
    "triage.noPrioritisation": "لا يوجد ترتيب حسب النمط الظاهري بعد: المرشحون مرتبون حسب المستوى والتأثير والندرة.",
    "triage.col.phenotype": "ترتيب النمط الظاهري",
    "triage.combined": "المجمّع",
    "triage.phenotypeScore": "النمط الظاهري",
    "nav.quality": "الجودة والتغطية",
    "nav.reanalysis": "صندوق إعادة التحليل",
    "nav.pedigree": "شجرة العائلة",
    "quality.kicker": "الجودة التقنية",
    "quality.title": "الجودة والتغطية",
    "quality.lead": "بوابة الجودة التقنية للتحليل وتغطية كل جين من جينات لوحة الحالة، وتُذكر كقيود في التقرير النهائي.",
    "quality.gate": "بوابة الجودة",
    "quality.noAssessment": "لا يوجد تقييم جودة مسجل بعد.",
    "quality.observations": "الملاحظات",
    "quality.coverageImport": "استيراد التغطية لكل جين",
    "quality.coverageHelp": "مفصولة بعلامة جدولة أو فاصلة: الجين، نسبة القواعد عند الحد الأدنى للعمق أو أعلى، متوسط العمق (اختياري). تُنتج من خط عمل المختبر المعتمد (مثل mosdepth أو Picard HsMetrics).",
    "quality.minDepth": "الحد الأدنى للعمق",
    "quality.coverageFile": "ملف التغطية",
    "quality.genesRecorded": "جين مسجل",
    "quality.coverageGaps": "فجوات التغطية في الجينات ضمن النطاق",
    "quality.threshold": "الحد",
    "quality.noPanel": "لم تُختر لوحة: كل الجينات المبلغ عنها ضمن النطاق",
    "family.kicker": "06ب · أدلة العائلة وفق ClinGen",
    "family.title": "حاسبة نقاط الطفرات المستجدة والتموضع المتقابل",
    "family.denovoHelp": "توصية ClinGen SVI للمعيارين PS2/PM6 الإصدار 1.1: نقاط لكل مريض غير قريب حسب خصوصية النمط الظاهري وتأكيد الأبوة؛ 0.5 داعم، 1 متوسط، 2 قوي، 4 قوي جدًا. تُقدَّم قواعد لجنة الخبراء الخاصة بالجين.",
    "family.pm3Help": "توصية ClinGen SVI للمعيار PM3 الإصدار 1.0: نقاط لكل مريض مصاب حسب الأليل الآخر والطور؛ الحد الأقصى للحالات متماثلة الزيجوت 1 وللمتغيرات غير المؤكدة 0.5؛ 0.5 داعم، 1 متوسط، 2 قوي، 4 قوي جدًا.",
    "family.proband": "المريض",
    "family.phenotype": "اتساق النمط الظاهري",
    "family.parentageConfirmed": "الأبوة مؤكدة",
    "family.otherAllele": "الأليل الآخر",
    "family.phaseConfirmed": "مؤكد التموضع المتقابل",
    "family.addProband": "إضافة مريض",
    "family.recessive": "جين متنحٍ دون متغير ممرض ثانٍ",
    "family.calculate": "احسب",
    "family.points": "نقاط",
    "family.notMet": "لم يُبلغ الحد",
    "family.use": "استخدم كقوة مقترحة",
    "quality.identity": "هوية العينة (فحص الجنس والثلاثي)",
    "quality.identityHelp": "الجنس الوراثي من أنماط الكروموسوم X (bcftools +guess-ploidy) مقارنة بالجنس المسجل؛ واتساق مندل الجسمي لثلاثي المريض والأب والأم (bcftools +mendelian2). الحد الأقصى لمعدل خطأ الثلاثي هو الحد المعتمد في مختبرك.",
    "quality.maxTrioError": "أقصى معدل خطأ للثلاثي",
    "quality.runIdentity": "تشغيل الفحوص",
    "quality.identityQueued": "تمت جدولة فحوص هوية العينة؛ أعد التحميل بعد قليل.",
    "quality.sample": "العينة",
    "quality.recordedSex": "الجنس المسجل",
    "quality.inferredSex": "الجنس الوراثي",
    "quality.xSites": "مواقع X",
    "quality.status": "الحالة",
    "quality.noIdentity": "لم تُجرَ فحوص هوية العينة لهذا التحليل.",
    "quality.trio": "الثلاثي",
    "quality.mendelianErrors": "أخطاء مندلية",
    "quality.genesWithCoverage": "جين بتغطية",
    "quality.meanDepth": "متوسط العمق",
    "quality.noGaps": "لا يوجد جين أقل من الحد",
    "quality.notReported": "لم يُبلغ عن تغطية",
    "quality.reportNote": "تُدرج هذه الفجوات في قيود التقرير.",
    "reanalysis.kicker": "إعادة التحليل",
    "reanalysis.title": "صندوق إعادة التحليل",
    "reanalysis.lead": "الحالات المتأثرة بإصدارات موارد جديدة (ClinVar وgnomAD وVEP والقواعد) أو معلومات سريرية جديدة. تُنشئ كل إعادة تحليل تحليلاً جديداً قابلاً للتتبع، وتخضع التقارير المعدلة للمراجعة والتوقيع المعتاد.",
    "reanalysis.trigger": "المحفز",
    "reanalysis.reason": "السبب",
    "reanalysis.fromStep": "من الخطوة",
    "reanalysis.status": "الحالة",
    "reanalysis.created": "تاريخ الإنشاء",
    "reanalysis.execute": "بدء إعادة التحليل",
    "reanalysis.started": "بدأت إعادة التحليل.",
    "reanalysis.none": "لا توجد حالات مرشحة لإعادة التحليل.",
    "pedigree.kicker": "العائلة",
    "pedigree.title": "شجرة العائلة",
    "pedigree.lead": "بنية العائلة للحالة الحالية، وتُستخدم في أدلة الوراثة والانعزال.",
    "pedigree.noCase": "اختر حالة أولاً.",
    "pedigree.none": "لا يوجد أفراد مسجلون في شجرة العائلة لهذه الحالة.",
    "pedigree.legend": "مربع = ذكر، دائرة = أنثى، معين = جنس غير معروف؛ ممتلئ = مصاب، مخطط = حالة غير معروفة؛ سهم أحمر = الحالة الدالة؛ ✓ = تم أخذ عينة.",
    "auth.workspaceContext": "مساحة عمل المختبر الجينومي",
    "auth.secure": "الوصول الآمن",
    "auth.login.title": "تسجيل الدخول إلى مساحة العمل",
    "auth.signup.trialTitle": "ابدأ تجربة SIRALOOM",
    "auth.signup.orgTitle": "أنشئ حساب SIRALOOM",
    "auth.login.body": "استخدم حساب المختبر المعتمد لك.",
    "auth.signup.trialBody": "لا يلزم إدخال وسيلة دفع. سيتم إنشاء مساحة العمل تلقائياً بعد التحقق من هويتك.",
    "auth.signup.orgBody": "سيتم إنشاء مساحة مؤسستك تلقائياً بعد التحقق من هويتك.",
    "auth.google": "المتابعة باستخدام Google",
    "auth.or": "أو",
    "auth.email": "البريد الإلكتروني",
    "auth.password": "كلمة المرور",
    "auth.working": "جارٍ التنفيذ…",
    "auth.signIn": "تسجيل الدخول",
    "auth.startTrial": "ابدأ التجربة المجانية",
    "auth.createAccount": "إنشاء حساب",
    "auth.resetPassword": "إعادة تعيين كلمة المرور",
    "auth.newUser": "جديد على SIRALOOM؟",
    "auth.startFreeTrial": "ابدأ تجربة مجانية",
    "auth.haveAccount": "لديك حساب بالفعل؟",
    "auth.firebaseMissing": "لم يتم إعداد Firebase لهذا النشر.",
    "auth.failed": "تعذر إكمال المصادقة.",
    "auth.invalidCredentials": "عنوان البريد الإلكتروني أو كلمة المرور غير صحيحة.",
    "auth.invalidEmail": "أدخل عنوان بريد إلكتروني صالحاً.",
    "auth.weakPassword": "اختر كلمة مرور تستوفي متطلبات أمان الحساب.",
    "auth.accessRestricted": "هذا الحساب غير مخول حالياً للوصول إلى مساحة عمل SIRALOOM. تواصل مع مسؤول المختبر.",
    "auth.sessionUnavailable": "تعذر على SIRALOOM التحقق من الوصول إلى مساحة العمل. تحقق من اتصال الخدمة وسجل الدخول مجدداً.",
    "auth.enterEmail": "أدخل عنوان بريدك الإلكتروني أولاً.",
    "auth.resetSent": "إذا كان هناك حساب يستخدم هذا العنوان، فسيتم إرسال رسالة لإعادة تعيين كلمة المرور.",
    "auth.resetFailed": "تعذر إرسال إعادة التعيين.",
    "auth.googleFailed": "تعذر إكمال تسجيل الدخول باستخدام Google.",
    "auth.signOutFailed": "تعذر تسجيل الخروج. حاول مرة أخرى.",
    "auth.orgSwitch": "هل تريد إعداد حساب مختبر إنتاجي بدلاً من ذلك؟",
    "onboarding.secure": "الوصول الآمن مطلوب",
    "onboarding.trialEyebrow": "التجربة المجانية لـ SIRALOOM",
    "onboarding.orgEyebrow": "إعداد المؤسسة",
    "onboarding.trialTitle": "مساحة تجربتك جاهزة للإنشاء",
    "onboarding.orgTitle": "إعداد مساحة عمل المختبر",
    "onboarding.trialBody": "ستنشئ SIRALOOM مساحة تجربتك الخاصة تلقائياً. لا يلزم إدخال وسيلة دفع.",
    "onboarding.orgBody": "ستنشيء SIRALOOM المؤسسة وتعيّنك دور المسؤول الأول من جهة الخادم.",
    "onboarding.labName": "اسم المختبر",
    "onboarding.optional": "اختياري",
    "onboarding.verifyBody": "نحتاج إلى بريد إلكتروني موثق قبل إنشاء مساحة العمل. تحقق من بريدك الوارد لرسالة التحقق من Firebase.",
    "onboarding.checking": "جارٍ التحقق…",
    "onboarding.verified": "لقد تحققت من بريدي الإلكتروني",
    "onboarding.resend": "إعادة إرسال رسالة التحقق",
    "onboarding.create": "ابدأ التجربة المجانية",
    "onboarding.createOrg": "إنشاء المؤسسة",
    "onboarding.creating": "جارٍ إنشاء مساحة العمل…",
    "onboarding.signOut": "تسجيل الخروج",
    "onboarding.returnSignIn": "العودة إلى تسجيل الدخول",
    "onboarding.accessRequired": "الوصول الآمن مطلوب",
    "onboarding.signInFirst": "يرجى تسجيل الدخول قبل بدء مساحة عمل SIRALOOM.",
    "onboarding.firebaseMissing": "لم يتم إعداد Firebase لهذا النشر.",
    "onboarding.verifySent": "تم إرسال رسالة التحقق.",
    "onboarding.verifyCheckFailed": "تعذر التحقق من حالة توثيق البريد الإلكتروني. حاول مرة أخرى.",
    "onboarding.verifyFailed": "تعذر إرسال رسالة التحقق. حاول مرة أخرى.",
    "onboarding.notVerified": "لم يتم توثيق بريدك الإلكتروني بعد. افتح رسالة التحقق من Firebase وحاول مرة أخرى.",
    "onboarding.createFailed": "تعذر إنشاء مساحة عمل SIRALOOM.",
    "invite.checking": "جارٍ التحقق من الدعوة…",
    "invite.firebaseMissing": "لم تتم تهيئة مصادقة Firebase لهذا النشر.",
    "invite.unavailable": "الدعوة غير متاحة",
    "invite.eyebrow": "الوصول إلى مؤسسة SIRALOOM",
    "invite.title": "قبول دعوة المختبر",
    "invite.description": "لا يمكن قبول هذه الدعوة إلا باستخدام حساب Firebase موثق يطابق عنوان البريد الإلكتروني الذي تلقى الدعوة.",
    "invite.tokenMissing": "رابط الدعوة لا يحتوي على رمز الدعوة.",
    "invite.verifyRequired": "يرجى توثيق بريدك الإلكتروني في Firebase قبل قبول الدعوة.",
    "invite.acceptFailed": "تعذر قبول الدعوة.",
    "invite.verificationSent": "تم إرسال رسالة التوثيق. وثّق عنوانك ثم عد إلى هذه الدعوة.",
    "invite.resendFailed": "تعذر إرسال رسالة التوثيق.",
    "invite.signIn": "سجّل الدخول للمتابعة",
    "invite.resend": "إعادة إرسال رسالة التوثيق",
    "invite.accepting": "جارٍ قبول الدعوة…",
    "invite.accept": "قبول الدعوة",
    "invite.switchAccount": "استخدام حساب آخر",
    "workflow.case": "الحالة",
    "workflow.specimen": "العينة",
    "workflow.variantFile": "ملف المتغيرات",
    "workflow.index": "الفهرس",
    "workflow.review": "المراجعة",
    "workflow.inputValidation": "التحقق من الإدخال",
    "workflow.normalization": "التطبيع",
    "workflow.annotation": "التعليق الجينومي",
    "workflow.population": "السياق السكاني",
    "workflow.evidence": "الأدلة",
    "workflow.acmg": "تقييم ACMG",
    "workflow.humanReview": "المراجعة البشرية",
    "workflow.reportability": "قابلية الإبلاغ",
    "workflow.report": "التقرير",
    "workflow.caseHistory": "سجل الحالة",
    "workflow.stageDetails": "تفاصيل المرحلة التقنية",
    "workspace.eyebrow": "مساحة عمل التفسير الجينومي",
    "workspace.subtitle": "VCF ← الأدلة ← المراجعة ← التقرير",
    "workspace.title": "مساحة عمل منضبطة لتفسير المتغيرات المتمحور حول الحالة.",
    "workspace.lead": "تابع تقدم التحليل، وافحص أدلة المتغيرات، واحسم بوابات المراجعة، واسترجع التقارير وسلسلة المصدر من سجل الحالة.",
    "workspace.startCase": "بدء حالة",
    "workspace.caseIdentifier": "معرّف الحالة",
    "workspace.clinicalIndication": "الداعي السريري",
    "workspace.registerSpecimen": "تسجيل العينة",
    "workspace.vcfIntake": "إدخال VCF",
    "workspace.selectSpecimen": "اختر عينة مسجلة…",
    "workspace.vcfSpecimenOptional": "العينة لهذا الملف (اختيارية لملفات المواقع فقط)",
    "workspace.inputPersisted": "يتم حفظ الإدخال قبل بدء التحليل.",
    "workspace.registerInput": "تسجيل الإدخال",
    "workspace.startAnalysis": "بدء التحليل",
    "workspace.durableWorkflow": "سير عمل مستمر",
    "audit.analysesCount": "تحليلات",
    "dashboard.apiError": "خطأ في الواجهة البرمجية",
    "triage.dataVersion": "البيانات",
    "audit.casesCount": "حالات",
    "audit.eventsCount": "أحداث",
    "audit.casesLoadFailed": "تعذر تحميل الحالات.",
    "audit.historyLoadFailed": "تعذر تحميل سجل التدقيق.",
    "reports.signedSha": "SHA-256 الموقّع",
    "reports.finalizeFailed": "تعذر إنهاء قابلية الإبلاغ.",
    "caseAccess.read": "قراءة",
    "caseAccess.write": "كتابة",
    "caseAccess.review": "مراجعة",
    "caseAccess.reportsLoadFailed": "تعذر تحميل التقارير.",
    "caseAccess.loadFailed": "تعذر تحميل صلاحيات الحالة.",
    "caseAccess.updated": "تم تحديث صلاحيات الحالة.",
    "caseAccess.revoked": "تم إلغاء صلاحيات الحالة.",
    "caseAccess.updateFailed": "تعذر تحديث صلاحيات الحالة.",
    "caseAccess.kicker": "صلاحيات المختبر",
    "caseAccess.title": "صلاحيات الحالة",
    "caseAccess.revoke": "إلغاء",
    "caseAccess.noMembers": "لا يوجد أعضاء نشطون.",
    "resources.retire": "إيقاف",
    "resources.retired": "تم إيقاف المورد.",
    "resources.retireReasonPrompt": "سبب الإيقاف (10 أحرف على الأقل)",
    "resources.stagingMax": "الحد الأقصى لتجهيز الموارد",
    "resources.notBuildSpecific": "غير مرتبط بإصدار جينوم",
    "resources.locationCachePlaceholder": "فارغ = ذاكرة الموارد التي يديرها المختبر",
    "resources.resourcesCount": "موارد",
    "resources.allStatuses": "جميع الحالات",
    "resources.allTypes": "جميع الأنواع",
    "resources.noChecksum": "لا يوجد مجموع تحقق",
    "resources.maxReleaseSize": "الحجم الأقصى للإصدار",
    "resources.attempt": "المحاولة",
    "resources.pendingCount": "معلّقة",
    "resources.qualification": "التأهيل",
    "resources.supportedProfiles": "ملفات مدعومة",
    "resources.sizeRequired": "حجم الإصدار بالبايت مطلوب.",
    "resources.checksumRequired": "مجموع SHA-256 من الناشر (64 حرفاً) مطلوب.",
    "resources.metadataObject": "يجب أن تكون البيانات الوصفية كائن JSON.",
    "resources.resetTemplate": "إعادة تعيين القالب",
    "resources.working": "جارٍ التنفيذ…",
    "resources.decisionPlaceholder": "مبرر القرار",
    "resources.profileId": "معرّف الملف",
    "resources.assay": "الفحص",
    "settings.day": "يوم",
    "settings.days": "أيام",
    "settings.creating": "جارٍ الإنشاء…",
    "settings.createInvitation": "إنشاء دعوة",
    "settings.invitationLinkNote": "بيانات اعتماد لاستخدام واحد؛ لا يخزنها SIRALOOM.",
    "settings.checking": "جارٍ الفحص…",
    "settings.memberRole": "الدور",
    "settings.memberStatus": "الحالة",
    "settings.membersLoadFailed": "تعذر تحميل الأعضاء.",
    "settings.emailRequired": "البريد الإلكتروني مطلوب.",
    "settings.invitationCreated": "تم إنشاء الدعوة.",
    "settings.invitationFailed": "تعذر إنشاء الدعوة.",
    "settings.membershipUpdated": "تم تحديث العضوية.",
    "settings.membershipFailed": "تعذر تحديث العضوية.",
    "settings.membersRefreshFailed": "تعذر تحديث قائمة الأعضاء.",
    "settings.orgAccess": "صلاحيات المؤسسة",
    "settings.labMembers": "أعضاء المختبر",
    "settings.noMembers": "لا يوجد أعضاء.",
    "settings.adminProtected": "يديره مسؤول آخر في المؤسسة.",
    "settings.inviteStaff": "دعوة موظف",
    "settings.expiresIn": "تنتهي خلال",
    "settings.invitationLink": "رابط الدعوة",
    "cases.invalidPrimaryShort": "فشل التحقق من ملف VCF الأساسي.",
    "cases.continueToIndex": "المتابعة إلى الفهرس",
    "cases.callerReviewReason": "خط استدعاء المتغيرات معتمد من المختبر؛ تم قبول اصطلاح الحقول الموثق.",
    "cases.loadFailed": "تعذر تحميل الحالة.",
    "cases.created": "تم إنشاء الحالة.",
    "cases.loaded": "تم تحميل الحالة.",
    "cases.createFailed": "فشل إنشاء الحالة.",
    "cases.specimenRequired": "معرّف العينة مطلوب.",
    "cases.specimenFailed": "فشل تسجيل العينة.",
    "cases.uploadingIndex": "جارٍ رفع الفهرس والتحقق منه…",
    "cases.uploadingVcf": "جارٍ رفع ملف VCF والتحقق منه…",
    "cases.uploadFailed": "فشل الرفع.",
    "cases.specimenSelect": "العينة",
    "cases.notSupplied": "غير مقدم",
    "review.rationaleRequired": "المبرر مطلوب",
    "review.proband": "المريض الأساسي",
    "review.sampled": "مأخوذ منه عينة",
    "review.sex": "الجنس",
    "review.parent": "الوالد",
    "review.parentMember": "الوالد",
    "review.childMember": "الابن",
    "review.currentVersion": "النسخة الحالية",
    "review.noConfirmationRecord": "لا يوجد سجل تأكيد",
    "review.due": "الاستحقاق",
    "review.consent": "الموافقة",
    "review.caseKicker": "الحالة",
    "review.unspecifiedSource": "مصدر غير محدد",
    "review.governanceLoadFailed": "تعذر تحميل الحوكمة السريرية.",
    "review.pedigreeLoadFailed": "تعذر تحميل شجرة العائلة.",
    "review.startFailed": "تعذر بدء المراجعة.",
    "review.criterionFailed": "فشلت مراجعة المعيار.",
    "review.reasonFirst": "سبب القرار مطلوب.",
    "review.approvedVersioned": "تم اعتماد التصنيف.",
    "review.moreEvidenceRequested": "تم طلب أدلة إضافية.",
    "review.actionFailed": "فشل إجراء المراجعة.",
    "review.memberFailed": "تعذر إضافة فرد العائلة.",
    "review.relationshipFailed": "تعذر إضافة العلاقة.",
    "review.segregationFailed": "تعذر حفظ ملاحظة الانعزال.",
    "review.inheritanceFailed": "تعذر تقييم نمط الوراثة.",
    "review.phenotypeFailed": "تعذر إضافة النمط الظاهري.",
    "review.confirmationFailed": "تعذر حفظ التأكيد.",
    "review.followUpFailed": "تعذر حفظ المتابعة.",
    "review.secondaryFailed": "تعذر حفظ قرار النتيجة الثانوية.",
    "review.s01": "01 · السؤال السريري",
    "review.s02": "02 · النمط الظاهري والمرض",
    "review.s03": "03 · الوراثة والانعزال",
    "review.addMember": "إضافة فرد",
    "review.noGenotype": "لا يوجد نمط جيني",
    "review.caseInheritanceContext": "سياق الوراثة في الحالة",
    "review.noCaseInheritance": "لا يوجد سجل.",
    "review.s04": "04 · المتغير والتكرار السكاني",
    "review.noData": "لا توجد بيانات",
    "review.s05": "05 · الفحص والجودة",
    "review.notAssigned": "غير معيّن",
    "review.s05b": "06 · ClinVar / ClinGen / الأدبيات / الوظيفة",
    "review.s06": "07 · تقييم ACMG / ClinGen",
    "review.noAutomatedRationale": "لا يوجد مبرر آلي.",
    "review.s07": "08 · قابلية الإبلاغ والتأكيد والمتابعة",
    "review.reportabilityDecision": "قابلية الإبلاغ",
    "review.s08": "09 · الاعتماد وسجل التدقيق",
    "workspace.reanalysisQueued": "تمت جدولة إعادة التحليل",
    "workspace.criterionSaved": "تم حفظ المراجعة",
    "workspace.reportDraftGenerated": "تم إنشاء مسودة التقرير",
    "workspace.unread": "غير مقروءة",
    "workspace.analysisVersion": "التحليل",
    "workspace.attempt": "المحاولة",
    "workspace.inputSize": "المدخلات",
    "workspace.estimatedForStep": "التقدير لهذه الخطوة",
    "workspace.resource": "المورد",
    "workspace.required": "مطلوب",
    "workspace.annotationCheckpoints": "نقاط حفظ التوصيف",
    "workspace.started": "بدأ",
    "workspace.lastUpdate": "آخر تحديث",
    "workspace.searchingPubmed": "جارٍ البحث في PubMed…",
    "workspace.searchPubmed": "بحث في PubMed",
    "workspace.literatureNoMatch": "لا توجد مراجع مرشحة",
    "workspace.citationCandidates": "مراجع مرشحة",
    "workspace.population": "السكان",
    "workspace.manualReassessmentRequired": "يلزم إعادة تقييم موثقة مع أدلة مرتبطة قبل الاعتماد.",
    "workspace.reportTitle": "تقرير المتغيرات من SIRALOOM",
    "workspace.chooseVcf": "اختر ملف VCF (.vcf, .vcf.gz, .vcf.bgz)",
    "workspace.loadCase": "تحميل الحالة",
    "workspace.createCase": "إنشاء حالة",
    "workspace.reanalysisReason": "إعادة تحليل الحالة بطلب من المختبر",
    "workspace.reanalysisFailed": "تعذر بدء إعادة التحليل.",
    "workspace.changeAwareFailed": "تعذر بدء إعادة التحليل المبنية على التغييرات.",
    "workspace.reviewStartFailed": "تعذر بدء المراجعة.",
    "workspace.pubmedNoMatch": "PubMed: لا توجد نتائج.",
    "workspace.pubmedRetrieved": "تم جلب مراجع PubMed المرشحة للتنقيح.",
    "workspace.pubmedFailed": "فشل البحث في PubMed. تحقق من إعدادات مورد PubMed.",
    "workspace.criterionReviewFailed": "فشلت مراجعة المعيار.",
    "workspace.moreEvidenceFailed": "فشل طلب أدلة إضافية.",
    "workspace.approvalFailed": "فشل الاعتماد.",
    "workspace.reportGenerationFailed": "فشل إنشاء التقرير.",
    "workspace.navClinicalContext": "السياق السريري",
    "workspace.navPhenotypes": "النمط الظاهري",
    "workspace.indicationPlaceholder": "تقييم السرطان الوراثي",
    "workspace.specimenId": "معرّف العينة",
    "workspace.referenceGenome": "الجينوم المرجعي",
    "workspace.humanActionRequired": "إجراء مطلوب",
    "workspace.nextRequiredAction": "الإجراء التالي",
    "workspace.openNextStep": "فتح",
    "workspace.literatureDiscovery": "الأدبيات",
    "workspace.annotatedGene": "الجين",
    "workspace.noGeneSymbol": "لا يوجد جين موصّف.",
    "workspace.openPubmed": "PubMed",
    "workspace.criterionReasonPlaceholder": "المبرر",
    "workspace.approvalReasonPlaceholder": "أساس القرار",
    "clinicalIntake.revision": "المراجعة",
    "clinicalIntake.noRevision": "لا توجد مراجعة",
    "clinicalIntake.savedNotice": "تم الحفظ",
    "clinicalIntake.saving": "جارٍ الحفظ…",
    "clinicalIntake.saveDraft": "حفظ كمسودة",
    "clinicalIntake.refreshing": "جارٍ التحديث…",
    "clinicalIntake.refresh": "تحديث",
    "clinicalIntake.history": "سجل المراجعات",
    "clinicalIntake.phenotypeReview": "مراجعة النمط الظاهري",
    "clinicalIntake.familyReview": "مراجعة التاريخ العائلي",
    "clinicalIntake.recordedBy": "سجّلها",
    "clinicalIntake.loadFailed": "تعذر تحميل السياق السريري.",
    "clinicalIntake.saveFailed": "تعذر حفظ السياق السريري.",
    "clinicalIntake.kicker": "ما قبل التحليل · السياق السريري",
    "clinicalIntake.title": "الإحالة والتقييم السريري",
    "clinicalIntake.referralContext": "الإحالة",
    "clinicalIntake.indication": "دواعي الإحالة",
    "clinicalIntake.indicationPlaceholder": "سبب الإحالة",
    "clinicalIntake.question": "السؤال السريري",
    "clinicalIntake.questionPlaceholder": "السؤال التشخيصي",
    "clinicalIntake.summary": "الملخص السريري",
    "clinicalIntake.summaryPlaceholder": "التاريخ والمسار والفحوصات",
    "clinicalIntake.ageSection": "العمر عند التقييم",
    "clinicalIntake.ageValue": "العمر",
    "clinicalIntake.agePlaceholder": "العمر",
    "clinicalIntake.ageUnit": "وحدة العمر",
    "clinicalIntake.ageAsOf": "العمر بتاريخ",
    "clinicalIntake.priorTesting": "الفحوصات السابقة",
    "clinicalIntake.addPriorTest": "إضافة فحص",
    "clinicalIntake.testType": "الفحص",
    "clinicalIntake.performedOn": "التاريخ",
    "clinicalIntake.laboratory": "المختبر",
    "clinicalIntake.accession": "رقم الإدخال",
    "clinicalIntake.resultStatus": "النتيجة",
    "clinicalIntake.artifactId": "معرّف الملف المرتبط",
    "clinicalIntake.artifactPlaceholder": "معرّف UUID للملف",
    "clinicalIntake.sourceReference": "مرجع المصدر",
    "clinicalIntake.sourceReferencePlaceholder": "معرّف التقرير",
    "clinicalIntake.resultSummary": "ملخص النتيجة",
    "clinicalIntake.resultSummaryPlaceholder": "ملخص النتيجة",
    "clinicalIntake.testPlaceholder": "المصفوفة الكروموسومية الدقيقة",
    "clinicalIntake.removeTest": "إزالة",
    "clinicalIntake.noPriorTests": "لا توجد فحوصات سابقة مسجلة.",
    "clinicalIntake.differentials": "التشخيصات التفريقية",
    "clinicalIntake.addDifferential": "إضافة تشخيص",
    "clinicalIntake.system": "نظام المصطلحات",
    "clinicalIntake.systemPlaceholder": "http://snomed.info/sct",
    "clinicalIntake.code": "الرمز",
    "clinicalIntake.display": "التشخيص",
    "clinicalIntake.certainty": "درجة اليقين",
    "clinicalIntake.clinicalStatus": "الحالة السريرية",
    "clinicalIntake.removeDifferential": "إزالة",
    "clinicalIntake.noDifferentials": "لا توجد تشخيصات تفريقية مسجلة.",
    "clinicalIntake.attestations": "إقرار المراجعة",
    "clinicalIntake.phenotypeReviewStatus": "مراجعة النمط الظاهري",
    "clinicalIntake.familyReviewStatus": "مراجعة التاريخ العائلي",
    "clinicalIntake.phenotypeNote": "ملاحظة مراجعة النمط الظاهري",
    "clinicalIntake.phenotypeNotePlaceholder": "مطلوبة عند عدم التقييم أو غياب النتائج",
    "clinicalIntake.familyNote": "ملاحظة التاريخ العائلي",
    "clinicalIntake.familyNotePlaceholder": "مطلوبة عند عدم التقييم أو غياب النتائج",
    "clinicalIntake.notApplicableReason": "سبب عدم الانطباق",
    "clinicalIntake.notApplicablePlaceholder": "مطلوب عند عدم الانطباق",
    "clinicalIntake.sourceDocs": "المستندات المصدرية (سطر لكل مستند)",
    "clinicalIntake.sourceDocsPlaceholder": "أرقام الإدخال أو معرّفات المستندات",
    "clinicalIntake.complete": "إكمال",
    "clinicalIntake.markNotApplicable": "غير منطبق",
    "clinicalIntake.noHistory": "لا توجد مراجعات مسجلة.",
    "phenotypeIntake.ontology": "أنطولوجيا HPO",
    "phenotypeIntake.saved": "تم حفظ الملاحظة",
    "phenotypeIntake.savedUnresolved": "تم حفظ الملاحظة؛ مصطلح HPO يتطلب مراجعة",
    "phenotypeIntake.familyMemberSubject": "فرد العائلة",
    "phenotypeIntake.saving": "جارٍ الحفظ…",
    "phenotypeIntake.save": "حفظ الملاحظة",
    "phenotypeIntake.refreshing": "جارٍ التحديث…",
    "phenotypeIntake.refresh": "تحديث",
    "phenotypeIntake.recorded": "الملاحظات المسجلة",
    "phenotypeIntake.proband": "المريض الأساسي",
    "phenotypeIntake.unresolvedTerm": "مصطلح غير محلول",
    "phenotypeIntake.observedAtMissing": "وقت الملاحظة غير مسجل",
    "phenotypeIntake.onset": "البداية",
    "phenotypeIntake.severity": "الشدة",
    "phenotypeIntake.severityTerm": "مصطلح الشدة",
    "phenotypeIntake.loadFailed": "تعذر تحميل ملاحظات النمط الظاهري.",
    "phenotypeIntake.saveFailed": "تعذر حفظ ملاحظة النمط الظاهري.",
    "phenotypeIntake.ageInvalid": "يجب أن تكون قيم العمر محدودة وغير سالبة.",
    "phenotypeIntake.ageUnitUnsupported": "وحدة عمر غير مدعومة.",
    "phenotypeIntake.kicker": "ما قبل التحليل · النمط الظاهري",
    "phenotypeIntake.title": "ملاحظات النمط الظاهري",
    "phenotypeIntake.termSection": "المصطلح والشخص",
    "phenotypeIntake.termSearch": "بحث HPO",
    "phenotypeIntake.termSearchPlaceholder": "سمة سريرية أو HP:0000000",
    "phenotypeIntake.hpoId": "معرّف HPO",
    "phenotypeIntake.termLabel": "تسمية المصطلح",
    "phenotypeIntake.termLabelPlaceholder": "تسمية HPO أو صياغة الطبيب",
    "phenotypeIntake.subject": "الشخص",
    "phenotypeIntake.subjectProband": "المريض الأساسي",
    "phenotypeIntake.status": "الحالة",
    "phenotypeIntake.observedAt": "وقت الملاحظة",
    "phenotypeIntake.searchResults": "نتائج بحث HPO",
    "phenotypeIntake.ontologyUnavailable": "لا يوجد إصدار HPO مؤهل نشط. تُحفظ المعرّفات المدخلة كغير محلولة وتتطلب مراجعة.",
    "phenotypeIntake.characterization": "التوصيف السريري",
    "phenotypeIntake.onsetDescription": "وصف البداية",
    "phenotypeIntake.onsetPlaceholder": "منذ الرضاعة",
    "phenotypeIntake.onsetAge": "عمر البداية",
    "phenotypeIntake.onsetAgePlaceholder": "العمر",
    "phenotypeIntake.ageUnit": "وحدة العمر",
    "phenotypeIntake.resolutionAge": "عمر الزوال",
    "phenotypeIntake.resolutionAgePlaceholder": "العمر",
    "phenotypeIntake.resolutionAgeUnit": "وحدة عمر الزوال",
    "phenotypeIntake.severityWording": "الشدة",
    "phenotypeIntake.severityPlaceholder": "الشدة",
    "phenotypeIntake.severityHpo": "معرّف HPO للشدة",
    "phenotypeIntake.hpoOptional": "HP:0012828",
    "phenotypeIntake.laterality": "الجانبية",
    "phenotypeIntake.temporal": "النمط الزمني",
    "phenotypeIntake.courseHpo": "معرّف HPO للمسار السريري",
    "phenotypeIntake.courseHpoPlaceholder": "HP:0031797",
    "phenotypeIntake.modifiers": "معدِّلات HPO",
    "phenotypeIntake.modifiersPlaceholder": "HP:0012832, HP:0025303",
    "phenotypeIntake.siteSection": "الموقع التشريحي والتكرار",
    "phenotypeIntake.siteSystem": "نظام المصطلحات",
    "phenotypeIntake.siteSystemPlaceholder": "http://snomed.info/sct",
    "phenotypeIntake.siteCode": "رمز الموقع",
    "phenotypeIntake.code": "الرمز",
    "phenotypeIntake.siteDisplay": "اسم الموقع",
    "phenotypeIntake.siteDisplayPlaceholder": "الموقع",
    "phenotypeIntake.episodes": "النوبات لكل فترة",
    "phenotypeIntake.count": "العدد",
    "phenotypeIntake.periodValue": "الفترة",
    "phenotypeIntake.period": "الفترة",
    "phenotypeIntake.periodUnit": "وحدة الفترة",
    "phenotypeIntake.provenance": "المصدر",
    "phenotypeIntake.source": "نوع المصدر",
    "phenotypeIntake.reference": "مرجع المصدر",
    "phenotypeIntake.referencePlaceholder": "معرّف المستند أو الإدخال",
    "phenotypeIntake.note": "ملاحظة سريرية",
    "phenotypeIntake.notePlaceholder": "ملاحظة سريرية",
    "phenotypeIntake.clear": "مسح",
    "phenotypeIntake.loading": "جارٍ التحميل…",
    "phenotypeIntake.none": "لا توجد ملاحظات مسجلة.",
    "phenotypeIntake.needsReview": "تتطلب مراجعة المصطلحات",
    "phenotypeIntake.attributes": "السمات السريرية",
    "phenotypeIntake.evidence": "دليل المصدر",
    "cases.callerReviewRequired": "مطلوب مراجعة أداة الاستدعاء قبل التحليل",
    "cases.callerReviewExplain": "يستخدم ملف VCF هذا اصطلاحاً خاصاً بأداة الاستدعاء (مثل GP بمقياس Phred في DRAGEN). يجب أن يقبله مدير المختبر وفق إجراء التشغيل القياسي للمسار المعتمد.",
    "cases.callerReviewAccept": "القبول بصفة مدير المختبر",
    "cases.callerReviewSopPrompt": "مرجع إجراء التشغيل القياسي لمسار أداة الاستدعاء المعتمد:",
    "cases.callerReviewRecorded": "سُجلت مراجعة أداة الاستدعاء. يمكن الآن تحليل الملف.",
    "workspace.cancelAnalysis": "إلغاء التحليل",
    "workspace.cancelReasonPrompt": "سبب إلغاء هذا التحليل (يُسجَّل في سجل التدقيق):",
    "workspace.cancelRequested": "طُلب الإلغاء. سيتوقف التحليل عند أقرب نقطة آمنة.",
    "workspace.analysisCancelled": "أُلغي التحليل.",
    "workspace.analysisCancelFailed": "تعذّر إلغاء التحليل.",
    "workspace.checkpointPersisted": "تُحفظ حالة نقاط التحقق على الخادم.",
    "workspace.analyzedVariants": "المتغيرات التي تم تحليلها",
    "workspace.waitingAnalysis": "بانتظار اكتمال التحليل",
    "workspace.variantsWillPopulate": "سيُملأ الجدول من حالة الخادم المستمرة بعد أن ينتج التعليق سجلات المتغيرات.",
    "workspace.completeReport": "تقرير المتغيرات الكامل",
    "workspace.allAnalyzedVariants": "جميع المتغيرات المحللة",
    "workspace.completeReportLead": "طبقة فحص لفريق المختبر. وهي منفصلة عن التقرير السريري المختصر.",
    "workspace.downloadCsv": "تنزيل CSV",
    "workspace.downloadJson": "تنزيل JSON",
    "workspace.noCompleteDataset": "لا توجد مجموعة بيانات كاملة للمتغيرات بعد",
    "workspace.completeDatasetPending": "ستتوفر بعد أن ينتج التعليق سجلات متغيرات مستمرة.",
    "workspace.first100Note": "يتم عرض أول 100 صف للفحص التفاعلي. نزّل CSV/JSON الكامل لمجموعة البيانات بأكملها.",
    "workspace.variantEvidence": "أدلة المتغير",
    "workspace.noVariantSelected": "لم يتم اختيار متغير",
    "workspace.selectVariantAfterAnalysis": "اختر متغيرًا بعد اكتمال التحليل.",
    "workspace.canonical": "قياسي",
    "workspace.normalization": "التطبيع",
    "workspace.noEvidence": "لا توجد سجلات أدلة بعد",
    "workspace.humanDecisionWorkspace": "مساحة المراجعة السريرية",
    "workspace.reviewPending": "تتوفر المراجعة بعد اكتمال التفسير",
    "workspace.automatedOutputProposed": "تبقى المخرجات الحاسوبية مقترحة حتى يتخذ المراجع إجراءً.",
    "workspace.proposedCurrent": "المقترح / الحالي",
    "workspace.startReview": "بدء المراجعة",
    "workspace.accept": "قبول",
    "workspace.reject": "رفض",
    "workspace.criterionReviewReason": "سبب مراجعة المعيار",
    "workspace.finalApprovalReason": "سبب الموافقة النهائية",
    "workspace.approveClassification": "اعتماد التصنيف",
    "workspace.requestMoreEvidence": "طلب مزيد من الأدلة",
    "workspace.generateReport": "إنشاء التقرير",
    "workspace.noReviewActions": "لا توجد إجراءات مراجعة بعد.",
    "workspace.finalReport": "التقرير النهائي",
    "workspace.noReportGenerated": "لم يتم إنشاء تقرير",
    "workspace.reportPending": "إنشاء التقرير يأتي بعد التفسير المعتمد من المراجع.",
    "workspace.reportSignoutReason": "مبرر اعتماد التقرير",
    "workspace.reportSignoutReasonRequired": "أدخل مبرر اعتماد إصدار هذا التقرير.",
    "workspace.reportSignoutRoleHelp": "دورك في المختبر لا يملك صلاحية اعتماد التقرير.",
    "workspace.reportSignoutRoleChecking": "جارٍ التحقق من صلاحية اعتماد التقرير…",
    "workspace.finalizeReport": "اعتماد التقرير",
    "workspace.downloadPdf": "تنزيل PDF",
    "workspace.caseTimeline": "الخط الزمني للحالة",
    "workspace.auditReconstructable": "يمكن إعادة بناء إجراءات سير العمل المهمة من سجل الحالة.",
    "workspace.noAuditEvents": "لا توجد أحداث تدقيق بعد",
    "workspace.exportHistory": "تصدير سجل الحالة الكامل",
    "workspace.export": "التصدير",
    "workspace.status": "الحالة",
    "workspace.downloadHistoryZip": "تنزيل ملف ZIP لسجل الحالة",
    "workspace.ready": "جاهز",
    "workspace.notSelected": "غير محدد",
    "workspace.created": "تم الإنشاء",
    "workspace.new": "جديد",
    "workspace.loading": "جارٍ التحميل…",
    "workspace.checkingBackend": "جارٍ فحص الخادم الخلفي…",
    "workspace.backendConnected": "الخادم الخلفي متصل",
    "workspace.reconnecting": "جارٍ إعادة الاتصال",
    "workspace.reviewRevision": "مراجعة الإصدار",
    "workspace.manualClassificationTitle": "التصنيف اليدوي مطلوب",
    "workspace.manualClassificationHelp": "تعذرت أتمتة تصنيف هذه المتغيرات باستخدام مواصفة ACMG معتمدة ومنطبقة. سجّل مقترحًا يدويًا مع مبرر موثق ودليل داعم؛ ولن يُعتمد قبل إكمال المراجعة المعتادة.",
    "workspace.manualClassificationResult": "التصنيف المقترح",
    "workspace.manualClassificationEvidence": "الدليل الداعم",
    "workspace.manualClassificationRationale": "مبرر التصنيف اليدوي",
    "workspace.manualClassificationSubmit": "حفظ المقترح اليدوي",
    "workspace.manualClassificationSaved": "تم حفظ المقترح اليدوي. ابدأ المراجعة واحصل على الاعتماد قبل متابعة قابلية الإبلاغ.",
    "workspace.manualClassificationEvidenceRequired": "اختر دليلًا داعمًا وأدخل مبررًا موثقًا.",
    "workspace.manualClassificationFailed": "تعذر حفظ مقترح التصنيف اليدوي.",
    "workspace.selectEvidence": "اختر سجل دليل",
    "workspace.classPathogenic": "ممرض",
    "workspace.classLikelyPathogenic": "مرجح الإمراض",
    "workspace.classVus": "متغير ذو دلالة غير مؤكدة (VUS)",
    "workspace.classLikelyBenign": "مرجح الحميدة",
    "workspace.classBenign": "حميد",
    "workspace.noClassification": "لا يوجد تصنيف",
    "workspace.noAutomatedRationale": "لا يوجد تبرير آلي مسجل.",
    "workspace.reportArtifact": "التفسير متاح في أثر التقرير.",
    "workspace.queued": "في قائمة الانتظار",
    "workspace.caseAndVcfFirst": "أنشئ/اختر حالة واختر VCF أولًا.",
    "workspace.errorLoadCase": "تعذر تحميل الحالة.",
    "workspace.errorCompleteReport": "تعذر تحميل تقرير المتغيرات الكامل.",
    "workspace.errorExportState": "تعذر قراءة حالة التصدير.",
    "workspace.errorVariantDetails": "تعذر تحميل تفاصيل المتغير.",
    "workspace.caseCreated": "تم إنشاء الحالة.",
    "workspace.caseLoaded": "تم تحميل الحالة الموجودة.",
    "workspace.caseCreationFailed": "فشل إنشاء الحالة.",
    "workspace.caseSpecimenRequired": "يلزم إدخال معرّف الحالة ومعرّف العينة.",
    "workspace.specimenRegistered": "تم تسجيل العينة للحالة.",
    "workspace.specimenRegistrationFailed": "فشل تسجيل العينة.",
    "workspace.specimenRequired": "سجّل عينة أو اخترها قبل رفع VCF.",
    "workspace.vcfSampleName": "اسم العينة المطابق تمامًا في ملف VCF",
    "workspace.sampleNameUnavailable": "غير محدد",
    "workspace.uploadFailed": "فشل الرفع.",
    "workspace.downloadFailed": "فشل التنزيل.",
    "workspace.caseVcfRequired": "يلزم وجود حالة وملف VCF مرفوع.",
    "workspace.analysisQueued": "تم وضع التحليل في قائمة التنفيذ. يمكنك إغلاق المتصفح؛ التنفيذ يتم على الخادم.",
    "workspace.analysisStartFailed": "فشل بدء التحليل.",
    "workspace.reviewStarted": "بدأت المراجعة.",
    "workspace.reviewReasonRequired": "يلزم إدخال سبب للمراجعة.",
    "workspace.reasonRequired": "يلزم إدخال سبب.",
    "workspace.moreEvidenceRequested": "تم طلب مزيد من الأدلة؛ يظل التصنيف معلقًا.",
    "workspace.approvalReasonRequired": "يلزم إدخال سبب للموافقة.",
    "workspace.classificationApproved": "تم اعتماد التصنيف.",
    "workspace.reportFinalized": "تم اعتماد التقرير نهائيًا.",
    "workspace.reportFinalizationFailed": "فشل اعتماد التقرير نهائيًا.",
    "workspace.reportRefreshFailed": "تم اعتماد التقرير نهائيًا، لكن تعذر تحميل الحالة الأحدث. حدّث الصفحة للتحقق.",
    "workspace.exportQueued": "تم وضع تصدير سجل الحالة الكامل في قائمة الانتظار. وهو مستقل عن جلسة المتصفح.",
    "workspace.exportFailed": "فشل تصدير الحالة.",
    "workspace.backendReconnectingPrefix": "جارٍ إعادة اتصال الخادم الخلفي: ",
    "workspace.connectionUnavailable": "الاتصال غير متاح",
    "workspace.inputRegisteredPrefix": "تم التحقق من الإدخال وتسجيله. SHA-256: ",
    "workspace.inputValidationFailedPrefix": "تم حفظ الملف لكن فشل التحقق من VCF؛ لا يمكن بدء التحليل. ",
    "workspace.downloadFailedPrefix": "فشل التنزيل: ",
    "workspace.variantsCount": "متغيرات",
    "workspace.rowsCount": "صفوف",
    "workspace.eventsCount": "أحداث",
    "workspace.unknown": "غير معروف",
    "workspace.noData": "لا توجد بيانات",
    "workspace.evidence": "دليل",
    "workspace.unknownSource": "مصدر غير معروف",
    "workspace.unversioned": "بدون إصدار",
    "workspace.service": "الخدمة 01",
    "workspace.pipeline": "خط المعالجة",
    "workspace.caseSection": "الحالة",
    "workspace.caseId": "معرّف الحالة",
    "workspace.specimenSection": "العينة",
    "workspace.blood": "دم",
    "workspace.saliva": "لعاب",
    "workspace.buccal": "مسحة شدقية",
    "workspace.other": "أخرى",
    "workspace.inputSection": "الإدخال",
    "workspace.phaseOne": "المرحلة 1",
    "workspace.choose": "اختيار",
    "workspace.artifactId": "معرّف الأثر",
    "workspace.executionSection": "التنفيذ",
    "workspace.interpretationSection": "التفسير",
    "workspace.position": "الموضع",
    "workspace.refAlt": "المرجع / البديل",
    "workspace.build": "البناء",
    "workspace.review": "المراجعة",
    "workspace.selected": "محدد",
    "workspace.open": "فتح",
    "workspace.evidenceSection": "الأدلة",
    "workspace.reviewSection": "المراجعة",
    "workspace.decisionHistory": "سجل القرارات",
    "workspace.reportSection": "التقرير",
    "workspace.auditSection": "التدقيق وسلسلة المصدر",
    "workspace.auditLead": "تُحفظ الخطوات الحاسوبية والموارد والأدلة وإجراءات المراجعين وأحداث التقارير في سجل الحالة.",
    "workspace.footer": "تظل النتائج العلمية خاضعة للموارد المهيأة والمراجعة ونطاق التحقق وحوكمة المختبر.",
    "workspace.reanalysisTitle": "إعادة التحليل",
    "workspace.reanalysisLead": "يبقى التحليل المكتمل غير قابل للتغيير. تنشئ إعادة التحليل إصداراً جديداً للتحليل وتعود عبر بوابات المراجعة والاعتماد المطلوبة.",
    "workspace.reanalysisRequest": "طلب إعادة التحليل",
    "workspace.reanalysisNotification": "قد يؤثر تحديث مورد علمي في حالة مكتملة.",
    "workspace.reanalysisAffected": "أول مرحلة متأثرة",
    "workspace.markRead": "تحديد كمقروء",
    "reports.validationDisclaimer": "يختلف التحقق من برنامج SIRALOOM عن التحقق السريري للمختبر أو الاعتماد أو الترخيص التنظيمي. ويظل الإصدار خاضعاً للموقّع المؤهل في المختبر وسياساته ومتطلبات الاختصاص القضائي.",
    "nav.resources": "الموارد",
    "resources.eyebrow": "تهيئة المختبر",
    "resources.title": "الموارد وملفات التحليل",
    "resources.lead": "سجّل الموارد العلمية التي يديرها المختبر، وراجع حالة التأهيل والموافقة، وتعرّف على الملفات التي يدعمها سير العمل الحالي.",
    "resources.refresh": "تحديث",
    "resources.catalog": "سجل الموارد",
    "resources.register": "تسجيل مورد",
    "resources.registerHelp": "تبدأ الموارد الجديدة التي يديرها المختبر كمرشّحة. التسجيل لا يسمح بالتنفيذ.",
    "resources.name": "اسم المورد",
    "resources.provider": "المزوّد / المحرك",
    "resources.type": "نوع المورد",
    "resources.version": "الإصدار الدقيق",
    "resources.build": "البناء المرجعي",
    "resources.accessMethod": "طريقة الوصول",
    "resources.location": "موقع التشغيل أو نقطة النهاية",
    "resources.checksum": "بصمة SHA-256 (إن وجدت)",
    "resources.license": "ملخص الترخيص / الشروط",
    "resources.populationDefinition": "تعريف المجموعة (اختياري)",
    "resources.metadata": "بيانات وصفية بصيغة JSON",
    "resources.registerCandidate": "تسجيل المورد المرشّح",
    "resources.pendingApprovals": "موافقات الموارد المعلّقة",
    "resources.noResources": "لا توجد موارد تطابق مرشح السجل الحالي.",
    "resources.noApprovals": "لا توجد موافقات معلّقة.",
    "resources.status": "الحالة",
    "resources.actions": "الإجراءات",
    "resources.qualify": "تشغيل التأهيل",
    "resources.requestApproval": "طلب الموافقة",
    "resources.qualificationVersion": "إصدار بروتوكول التأهيل",
    "resources.activate": "التفعيل بعد الموافقة",
    "resources.approve": "موافقة",
    "resources.reject": "رفض",
    "resources.defer": "تأجيل",
    "resources.reason": "سبب القرار",
    "resources.reasonRequired": "يلزم إدخال سبب لقرار الموافقة.",
    "resources.metadataInvalid": "يجب أن تكون البيانات الوصفية بصيغة JSON صحيحة.",
    "resources.registered": "تم تسجيل المورد المرشّح.",
    "resources.qualificationResult": "نتيجة التأهيل",
    "resources.qualificationBlocked": "لم يجتز التأهيل. راجع العوائق المعروضة ولا تتجاوزها.",
    "resources.approvalRequested": "تم إنشاء طلب الموافقة.",
    "resources.approvalDecided": "تم تسجيل قرار الموافقة.",
    "resources.activated": "تم طلب تفعيل المورد.",
    "resources.apiUnavailable": "تعذر الوصول إلى واجهة الموارد.",
    "resources.lifecycleNote": "دورة الحياة: تسجيل ← تجهيز والتحقق ← التأهيل ← طلب موافقة المختبر ← الموافقة ← التفعيل ← الربط بملف التحليل المقصود.",
    "resources.stagingGap": "لا يمكن تجهيز الإصدارات العامة عبر HTTPS إلا بعد اعتماد نطاق الناشر وإدخال بصمة SHA-256 وحجم الإصدار المتوقع. تُفحص السعة قبل الإرسال إلى التنفيذ، ويظل التأهيل وموافقة المختبر مطلوبين قبل الاستخدام.",
    "resources.profiles": "ملفات التحليل المضمنة",
    "resources.profileHelp": "هذه معرّفات الملفات الموجودة في إصدار الخلفية الحالي. يحدد الملف القدرات المطلوبة؛ ولا يسجّل الموارد أو يوافق عليها.",
    "resources.requiredCapabilities": "القدرات المطلوبة",
    "resources.accessPolicy": "سياسة موارد المختبر",
    "resources.candidateOnly": "مرشّح فقط",
    "resources.organization": "المؤسسة",
    "resources.sourceExecutionMetadata": "بيانات المصدر والتنفيذ",
    "resources.sourceExecutionHelp": "أدخل عقود المصدر/الناشر والتنفيذ في JSON. استخدم إصدارات وروابط وسياسات وصول وإعدادات أدوات دقيقة، ولا تُدخل الأسرار.",
    "resources.loadError": "تعذر تحميل بيانات الموارد.",
    "resources.operationFailed": "فشلت عملية المورد.",
    "resources.providerFailures": "إخفاقات اكتشاف المزوّد العلمي",
    "resources.providerFailureRecords": "سجل إخفاقات المزوّد",
    "resources.providerFailuresHelp": "تُعرض إخفاقات الاكتشاف المجدولة الحديثة من سجل التدقيق غير القابل للتغيير. لا تُعرض رسائل الاستثناءات.",
    "resources.loadingProviderFailures": "جارٍ تحميل سجل إخفاقات المزوّد…",
    "resources.providerFailuresLoadError": "تعذر تحميل سجل إخفاقات المزوّد.",
    "resources.noProviderFailures": "لا توجد إخفاقات مسجلة للمزوّدين.",
    "resources.failureType": "نوع الإخفاق",
    "resources.failureTime": "وقت التسجيل",
    "resources.auditHash": "بصمة حدث التدقيق",
    "workspace.gateRequired": "خطوات سير العمل التي تنتظر إجراءً بشريًا",
    "workspace.resolveGate": "حسم بوابة سير العمل",
    "workspace.gateDecision": "القرار",
    "workspace.gateAccept": "قبول ومتابعة",
    "workspace.gateOverride": "تجاوز مع توثيق المبررات",
    "workspace.gateMoreEvidence": "طلب أدلة إضافية",
    "workspace.gateRetry": "رفض وإعادة المحاولة",
    "workspace.gateReason": "السبب (مطلوب)",
    "workspace.gateInputsChanged": "لقد غيّرت الإدخال أو السياق السريري أو المورد الخاضع للحوكمة قبل إعادة المحاولة",
    "workspace.gateSubmit": "تسجيل القرار",
    "workspace.gateResolved": "تم تسجيل قرار البوابة وتحديث حالة سير العمل.",
    "workspace.gateRetryNeedsChange": "قبل إعادة المحاولة، وثّق تغييرًا فعليًا في الإدخال أو السياق السريري أو المورد.",
    "workspace.analysisProfile": "ملف التحليل",
    "workspace.toolchainProfile": "ملف تنفيذ الأدوات العلمية",
    "workspace.toolchainUnavailable": "تعذر تحميل ملفات النشر · سيتم استخدام الملف الافتراضي المهيأ",
    "workspace.toolchainDefault": "الافتراضي للنشر",
    "workspace.assayProfile": "ملف ضبط جودة الفحص المخبري",
    "workspace.noClinicalAssay": "لم يتم اختيار فحص · للتقييم التحليلي فقط",
    "workspace.assayQcGateNotice": "يتطلب إنشاء التقرير السريري واعتماده ملف فحص نشطًا وتقييم ضبط جودة ناجحًا ومراجعًا.",
    "workspace.preflightTitle": "فحص جاهزية الموارد",
    "workspace.preflightBlocked": "تم الحظر قبل الإرسال للتنفيذ",
    "workspace.preflightReady": "خطة الموارد جاهزة",
    "workspace.preflightDetails": "افحص جاهزية المراحل والموارد المحددة",
    "workspace.preflightIssues": "مشكلات الموارد",
    "workspace.preflightNoIssues": "لم يُرجع فحص الجاهزية مشكلات موارد.",
    "workspace.profileWes38": "تسلسل الإكسوم القياسي · GRCh38",
    "workspace.profileWgs38": "تسلسل الجينوم القياسي · GRCh38",
    "workspace.profileWes37": "تسلسل الإكسوم القياسي · GRCh37",
    "workspace.files": "ملفات الحالة",
    "workspace.filesLead": "تظهر ملفات الإدخال والآثار الناتجة هنا مع البناء المسجل وحالة التحقق والحجم وبصمة SHA-256.",
    "workspace.refreshFiles": "تحديث الملفات",
    "workspace.noFiles": "لم تُسجّل ملفات لهذه الحالة بعد.",
    "workspace.downloadArtifact": "تنزيل",
    "workspace.size": "الحجم",
    "workspace.sha256": "SHA-256",
    "workspace.validationStatus": "التحقق",
    "workspace.createdAt": "تاريخ الإنشاء",
    "resources.stagingReady": "اجتاز فحص التخزين؛ الإصدار جاهز للتجهيز.",
    "resources.stageRelease": "تجهيز الإصدار",
    "resources.globalDiscovery": "اكتشاف عام",
    "resources.globalDiscoveryDetails": "فحص مصدر الإصدار والحوكمة",
    "resources.globalDiscoveryNotice": "تم اكتشاف هذا الإصدار مركزيًا. لم تتم الموافقة عليه أو جعله قابلًا للتنفيذ في هذا المختبر. راجع الناشر والترخيص/الشروط وأدلة البصمة ودعم التجهيز الخاص بالمزوّد قبل تسجيل إصدار تابع للمختبر. لا تحدد الأدلة على أنها متحققة ما لم يتم التحقق منها بشكل مستقل.",
    "resources.prepareStaging": "التحضير وفحص التخزين",
    "resources.executeStaging": "التنزيل والتحقق",
    "resources.stagingRecords": "محاولات التجهيز",
    "resources.sourceUrl": "رابط المصدر أو مسار ملف مثبت في المختبر",
    "resources.expectedSize": "الحجم المتوقع (بايت)",
    "resources.expectedSha256": "بصمة SHA-256 المتوقعة",
    "resources.storageAvailable": "مساحة التخزين المتاحة",
    "resources.storageRequired": "مساحة التخزين المطلوبة",
    "resources.allowedHosts": "نطاقات الناشرين المعتمدة",
    "resources.remoteStagingDisabled": "التجهيز عن بُعد معطل حتى يضبط المختبر نطاقات الناشرين المعتمدة.",
    "resources.noStagingRecords": "لا توجد محاولات تجهيز لهذا الإصدار.",
    "resources.stagingQueued": "تم وضع مهمة التجهيز في قائمة الانتظار. ستُحدّث الصفحة الحالة أثناء التنفيذ.",
    "resources.stagingRunning": "التجهيز قيد التنفيذ",
    "resources.stagingCompleted": "اكتمل التجهيز والتحقق من السلامة",
    "resources.stagingBlocked": "التجهيز محظور. راجع خطأ الجاهزية أو سلامة البيانات.",
    "resources.stagingError": "خطأ التجهيز",
    "resources.resourceCacheRoot": "مخزن الموارد المؤقت",
    "resources.retryStaging": "إعادة محاولة التجهيز",
    "resources.stagingPolicy": "يقتصر التجهيز عن بُعد على الإصدارات العامة المعتمدة عبر HTTPS. تتطلب الموارد الموثقة أو المرخصة موائمًا خاصًا بالمزوّد.",
    "resources.observedSize": "الحجم الفعلي",
    "resources.observedSha256": "بصمة SHA-256 الفعلية",
    "workspace.capacityPreflight": "فحص سعة التخزين قبل التحليل",
    "workspace.capacityEstimate": "السعة المقدرة المطلوبة",
    "workspace.capacityNotConfigured": "فحص السعة غير مضبوط. فعّله في نشر المختبر.",
    "workspace.capacityReservationNotProvided": "هذا تقدير لحظي وليس حجزًا للتخزين؛ قد تستهلك الأعمال المتزامنة المساحة.",
    "workspace.availableStorage": "المتاح",
    "workspace.totalStorage": "الإجمالي",
    "workspace.storageCapacityIssue": "مشكلة في السعة",
    "resources.storageCapacity": "سعة تخزين النشر",
    "resources.uploadLimit": "حد الرفع المضبوط",
    "resources.capacityPreflightEnabled": "فحص سعة التحليل مفعّل",
    "resources.capacityPreflightDisabled": "فحص سعة التحليل معطّل",
    "resources.totalStorage": "الإجمالي",
    "resources.usedStorage": "المستخدم",
    "resources.freeStorage": "المتاح",
    "resources.storageWritable": "قابل للكتابة",
  },
};
