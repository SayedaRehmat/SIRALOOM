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
  | "resources.qualificationRunning"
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
  | "workspace.pipelineName"
  | "workspace.pipelineValidated"
  | "workspace.technicalDetails"
  | "workspace.assayProfile"
  | "workspace.noClinicalAssay"
  | "workspace.assayQcGateNotice"
  | "workspace.preflightTitle"
  | "workspace.preflightBlocked"
  | "workspace.preflightReady"
  | "workspace.preflightDetails"
  | "workspace.preflightIssues"
  | "workspace.preflightNoIssues"
  | "cnv.kind"
  | "cnv.kindSmall"
  | "cnv.kindCnv"
  | "cnv.kindHelp"
  | "cnv.facts"
  | "cnv.change"
  | "cnv.loss"
  | "cnv.gain"
  | "cnv.copies"
  | "cnv.place"
  | "cnv.uncertain"
  | "cnv.population"
  | "cnv.populationMissing"
  | "cnv.populationNone"
  | "cnv.regions"
  | "cnv.region"
  | "cnv.covered"
  | "cnv.hi"
  | "cnv.ts"
  | "cnv.genes"
  | "cnv.part"
  | "cnv.whole"
  | "cnv.exon"
  | "cnv.intron"
  | "cnv.all"
  | "cnv.fewer"
  | "cnv.scoreHelp"
  | "cnv.points"
  | "cnv.total"
  | "cnv.limits"
  | "cnv.criterion"
  | "cnv.meaning"
  | "cnv.value"
  | "cnv.basis"
  | "cnv.basisHelp"
  | "cnv.proposed"
  | "cnv.check"
  | "cnv.counts"
  | "cnv.remove"
  | "cnv.removed"
  | "cnv.add"
  | "cnv.why"
  | "cnv.save"
  | "cnv.manual"
  | "cnv.calls"
  | "cnv.toDecide"
  | "cnv.decision"
  | "cnv.decision.CANDIDATE"
  | "cnv.decision.COMMON"
  | "cnv.decision.NO_EXON"
  | "cnv.decision.OUTSIDE_PANEL"
  | "cnv.leftOut"
  | "pgx.title"
  | "pgx.add"
  | "pgx.addHelp"
  | "pgx.allGenes"
  | "pgx.formHelp"
  | "pgx.change"
  | "pgx.noChange"
  | "pgx.medicine"
  | "pgx.advice"
  | "pgx.strength"
  | "pgx.strength.Optional"
  | "pgx.strength.Moderate"
  | "pgx.strength.Strong"
  | "pgx.notExamined"
  | "pgx.usual"
  | "pgx.uncertain"
  | "pgx.noAdvice"
  | "pgx.quoted"
  | "genes.category.USUAL"
  | "genes.category.CHANGES_MEDICINES"
  | "policies.pgx"
  | "policies.pgxHelp"
  | "chromosomes.title"
  | "chromosomes.chromosome"
  | "chromosomes.classHelp"
  | "chromosomes.add"
  | "chromosomes.addHelp"
  | "chromosomes.sexOrdered"
  | "chromosomes.methodExample"
  | "chromosomes.examined"
  | "chromosomes.all"
  | "chromosomes.none"
  | "chromosomes.changes"
  | "chromosomes.noChanges"
  | "chromosomes.copies"
  | "chromosomes.percent"
  | "chromosomes.addChange"
  | "chromosomes.sexLines"
  | "chromosomes.karyotype"
  | "chromosomes.addLine"
  | "genes.category.CHANGED"
  | "genes.category.NOT_READ"
  | "policies.chromosomes"
  | "policies.chromosomesHelp"
  | "genes.ordered"
  | "genes.name.SMN1"
  | "genes.name.HBA"
  | "genes.name.CYP21A2"
  | "genes.name.GBA1"
  | "genes.name.PMS2"
  | "genes.side1"
  | "genes.side2"
  | "genes.sideHelp"
  | "genes.phased"
  | "genes.total.CYP21A2"
  | "genes.total.GBA1"
  | "genes.total.PMS2"
  | "rearrangements.kind"
  | "rearrangements.noElements"
  | "rearrangements.kindHelp"
  | "rearrangements.change"
  | "rearrangements.others"
  | "rearrangements.notShown"
  | "rearrangements.noPopulation"
  | "rearrangements.classHelp"
  | "policies.rearrangements"
  | "policies.rearrangementsHelp"
  | "repeats.kind"
  | "repeats.kindHelp"
  | "repeats.count"
  | "repeats.ranges"
  | "repeats.normalTo"
  | "repeats.diseaseFrom"
  | "repeats.missing"
  | "repeats.category.NORMAL"
  | "repeats.category.INTERMEDIATE"
  | "repeats.category.REDUCED"
  | "repeats.category.PREMUTATION"
  | "repeats.category.EXPANDED"
  | "repeats.category.CARRIER"
  | "repeats.category.SIZE_UNCERTAIN"
  | "repeats.category.MOTIF_UNKNOWN"
  | "repeats.category.NO_RESULT"
  | "policies.repeats"
  | "policies.repeatsHelp"
  | "genes.title"
  | "genes.method"
  | "genes.result"
  | "genes.meaning"
  | "genes.category.NORMAL"
  | "genes.category.NOT_CARRIER"
  | "genes.category.CARRIER"
  | "genes.category.AFFECTED"
  | "genes.category.PREDISPOSITION"
  | "genes.category.RISK_RAISED"
  | "genes.category.NO_RESULT"
  | "genes.category.UNSETTLED"
  | "genes.category.EXTRA_COPY"
  | "genes.class"
  | "genes.why"
  | "genes.save"
  | "genes.classHelp"
  | "genes.add"
  | "genes.addHelp"
  | "genes.way"
  | "genes.wayFile"
  | "genes.wayForm"
  | "genes.file"
  | "genes.unknown"
  | "genes.smn1"
  | "genes.smn2"
  | "genes.marker"
  | "genes.notExamined"
  | "genes.notFound"
  | "genes.found"
  | "genes.modifier"
  | "genes.first"
  | "genes.second"
  | "genes.examined"
  | "genes.variant"
  | "genes.onCopies"
  | "genes.addVariant"
  | "genes.confirmSample"
  | "genes.start"
  | "policies.genes"
  | "policies.genesHelp"
  | "mito.kind"
  | "mito.kindHelp"
  | "mito.facts"
  | "mito.level"
  | "mito.depth"
  | "mito.effect"
  | "mito.population"
  | "mito.populationText"
  | "mito.levelHelp"
  | "mito.criteria"
  | "mito.class"
  | "mito.conflict"
  | "mito.strength"
  | "mito.none"
  | "mito.why"
  | "mito.save"
  | "mito.manual"
  | "mito.calls"
  | "mito.limit"
  | "mito.decision.CANDIDATE"
  | "mito.decision.COMMON"
  | "mito.decision.NO_GENE"
  | "mito.decision.SYNONYMOUS"
  | "mito.decision.LOW_LEVEL"
  | "mito.decision.FILTERED_BY_THE_CALLER"
  | "policies.mito"
  | "policies.mitoHelp"
  | "policies.mitoLevel"
  | "dataSources.use.gnomad_mt"
  | "combined.title"
  | "combined.small"
  | "combined.aside"
  | "combined.all"
  | "combined.help"
  | "combined.phaseHelp"
  | "combined.pm3"
  | "combined.half"
  | "combined.inside"
  | "combined.insideNone"
  | "combined.insideAgainst"
  | "reports.joined"
  | "reports.joinedHelp"
  | "policies.cnv"
  | "policies.cnvHelp"
  | "policies.cnvState"
  | "policies.cnvOff"
  | "policies.cnvOn"
  | "policies.cnvValidation"
  | "policies.approveCnv"
  | "dataSources.use.mane"
  | "dataSources.use.clingen_dosage"
  | "dataSources.use.gnomad_sv"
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
  | "resources.localSourceRoots"
  | "resources.localStagingDisabled"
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
  | "quality.records"
  | "quality.recordsHelp"
  | "quality.recordsTotal"
  | "quality.recordsVariants"
  | "quality.recordsAll"
  | "quality.recordKind"
  | "quality.recordCount"
  | "quality.recordHandling"
  | "quality.recordStated"
  | "quality.recordNamed"
  | "quality.recordInfo"
  | "quality.recordStatement"
  | "quality.recordStatementPlaceholder"
  | "quality.recordStatementSave"
  | "quality.recordStatementSaved"
  | "quality.recordStatementRole"
  | "quality.recordStatementDone"
  | "quality.recordShow"
  | "quality.kind_STRUCTURAL"
  | "quality.kind_COPY_NUMBER"
  | "quality.kind_REPEAT_EXPANSION"
  | "quality.kind_MITOCHONDRIAL"
  | "quality.kind_GVCF_UNRESOLVED"
  | "quality.kind_SPANNING_UNRESOLVED"
  | "quality.kind_SYMBOLIC_BESIDE"
  | "quality.kind_TELOMERE"
  | "quality.kind_TELOMERE_AFTER"
  | "quality.kind_NON_PRIMARY"
  | "quality.kind_REFERENCE_ONLY"
  | "quality.kind_GVCF_REFERENCE_BLOCKS"
  | "quality.kind_UNREADABLE"
  | "quality.kind_NOT_ANNOTATED"
  | "quality.coverageGaps"
  | "quality.threshold"
  | "quality.noPanel"
  | "family.kicker"
  | "family.title"
  | "family.denovoHelp"
  | "family.pm3Help"
  | "pedigree.edit"
  | "pedigree.remove"
  | "pedigree.removed"
  | "pedigree.removeQuestion"
  | "pedigree.saveMember"
  | "pedigree.cancelEdit"
  | "pedigree.genotypes"
  | "pedigree.genotypesHelp"
  | "pedigree.genotypesRead"
  | "pedigree.genotypesCandidates"
  | "pedigree.genotypesMissing"
  | "pedigree.genotypesNotRun"
  | "pedigree.genotypesReading"
  | "pedigree.genotypesReadButton"
  | "pedigree.genotypesSlow"
  | "triage.prioritisationDone"
  | "triage.prioritisationFailed"
  | "triage.prioritisationRunning"
  | "triage.col.origin"
  | "triage.inTrans"
  | "triage.mother"
  | "triage.noCall"
  | "triage.father"
  | "triage.origin.MATERNAL"
  | "triage.origin.PATERNAL"
  | "triage.origin.DE_NOVO_CANDIDATE"
  | "triage.origin.AMBIGUOUS"
  | "triage.origin.UNKNOWN"
  | "triage.origin.MATERNAL_ONE_PARENT_TESTED"
  | "triage.origin.PATERNAL_ONE_PARENT_TESTED"
  | "family.segTitle"
  | "family.segHelp"
  | "family.segNone"
  | "family.segAffected"
  | "family.segCarrier"
  | "family.segObligate"
  | "family.segMeioses"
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
  | "quality.maxHetOutlier"
  | "quality.maxHomAltLow"
  | "quality.runIdentity"
  | "quality.identityQueued"
  | "quality.sample"
  | "quality.recordedSex"
  | "quality.inferredSex"
  | "quality.xSites"
  | "quality.status"
  | "quality.noIdentity"
  | "quality.trio"
  | "quality.alleleBalance"
  | "quality.identityMatch"
  | "quality.identityMatchWarn"
  | "quality.alleleBalanceWarn"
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
  | "specs.invalidJson"
  | "specs.generalInstalled"
  | "specs.generalExists"
  | "specs.generalHelp"
  | "specs.installGeneral"
  | "specs.allOtherGenes"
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
  | "patient.title"
  | "patient.complete"
  | "patient.incomplete"
  | "patient.full_name"
  | "patient.date_of_birth"
  | "patient.sex"
  | "patient.medical_record_number"
  | "patient.ordering_clinician"
  | "patient.ordering_institution"
  | "patient.requisition_id"
  | "patient.save"
  | "patient.saved"
  | "variants.gnomadQcFailed"
  | "variants.gnomadQcFailedHelp"
  | "policies.independence"
  | "policies.independenceDefault"
  | "policies.independentApproval"
  | "policies.independentSignout"
  | "policies.approveIndependence"
  | "policies.diseaseContext"
  | "policies.diseaseContextDefault"
  | "policies.diseaseContextMode"
  | "policies.diseaseRequire"
  | "policies.diseaseAssume"
  | "policies.approveDiseaseContext"
  | "policies.lofTitle"
  | "policies.lofDefault"
  | "policies.lofGenes"
  | "policies.lofFile"
  | "policies.lofLoaded"
  | "policies.approveLof"
  | "resources.supersedeConfirm"
  | "readiness.title"
  | "readiness.intro"
  | "readiness.run"
  | "readiness.running"
  | "readiness.loadFailed"
  | "readiness.status.READY"
  | "readiness.status.READY_WITH_WARNINGS"
  | "readiness.status.NOT_READY"
  | "readiness.counts"
  | "readiness.checkedAt"
  | "readiness.showPassing"
  | "readiness.allPass"
  | "readiness.check.PASS"
  | "readiness.check.WARN"
  | "readiness.check.FAIL"
  | "readiness.fix"
  | "cutoffs.title"
  | "cutoffs.intro"
  | "cutoffs.counts"
  | "cutoffs.selectProposed"
  | "cutoffs.criterion"
  | "cutoffs.value"
  | "cutoffs.source"
  | "cutoffs.notFrequency"
  | "cutoffs.cannotCite"
  | "cutoffs.reason"
  | "cutoffs.reference"
  | "cutoffs.policyReference"
  | "cutoffs.apply"
  | "cutoffs.applied"
  | "cutoffs.notApplied"
  | "candidates.title"
  | "candidates.intro"
  | "candidates.run"
  | "candidates.none"
  | "candidates.score"
  | "candidates.part.classification"
  | "candidates.part.tier"
  | "candidates.part.phenotype"
  | "candidates.part.inheritance"
  | "candidates.part.family"
  | "phenotypeIntake.noteSection"
  | "phenotypeIntake.noteHelp"
  | "phenotypeIntake.noteFind"
  | "phenotypeIntake.noteAccept"
  | "phenotypeIntake.noteAdded"
  | "phenotypeIntake.noteUnavailable"
  | "triage.col.inHouse"
  | "reports.clinvarExport"
  | "reports.clinvarExportHelp"
  | "reports.clinvarExported"
  | "reports.clinvarSkipped"
  | "work.title"
  | "work.unavailable"
  | "work.target"
  | "work.stage.NO_ANALYSIS"
  | "work.stage.ANALYSING"
  | "work.stage.NEEDS_ATTENTION"
  | "work.stage.IN_REVIEW"
  | "work.stage.AWAITING_SIGN_OUT"
  | "work.stage.SIGNED"
  | "work.tat"
  | "work.overdue"
  | "work.overdueOne"
  | "work.case"
  | "work.stage"
  | "work.age"
  | "work.days"
  | "reports.signingOut"
  | "integration.title"
  | "integration.intro"
  | "integration.loadFailed"
  | "integration.actionFailed"
  | "integration.keys"
  | "integration.keyName"
  | "integration.keyPrefix"
  | "integration.lastUsed"
  | "integration.status"
  | "integration.revoke"
  | "integration.createKey"
  | "integration.newKey"
  | "integration.newKeyNote"
  | "integration.testCodes"
  | "integration.testCodesNone"
  | "integration.testCodesFile"
  | "integration.codesLoaded"
  | "integration.approveCodes"
  | "integration.delivery"
  | "integration.deliveryNone"
  | "integration.format"
  | "integration.transport"
  | "integration.url"
  | "integration.host"
  | "integration.port"
  | "integration.receivingApp"
  | "integration.receivingFacility"
  | "integration.includePdf"
  | "integration.approveDelivery"
  | "integration.log"
  | "integration.logEmpty"
  | "integration.time"
  | "integration.direction"
  | "integration.messageType"
  | "integration.order"
  | "integration.detail"
  | "integration.inbound"
  | "integration.outbound"
  | "integration.attempts"
  | "integration.retry"
  | "integration.retryQueued"
  | "policies.geneCriteriaTitle"
  | "policies.geneCriteriaDefault"
  | "policies.geneCriteriaFile"
  | "policies.approveGeneCriteria"
  | "workspace.interpretationSummary"
  | "workspace.interpretationPlaceholder"
  | "policies.labIdentity"
  | "policies.labIdentityDefault"
  | "policies.labName"
  | "policies.labAddress"
  | "policies.labContact"
  | "policies.labDirector"
  | "policies.labAccreditations"
  | "policies.labMethodology"
  | "policies.labNegative"
  | "policies.approveLabIdentity"
  | "reports.signoutReason"
  | "reports.signoutReasonPlaceholder"
  | "variants.scopeCandidates"
  | "variants.title"
  | "variants.scope"
  | "variants.scopeCoding"
  | "variants.scopeAll"
  | "variants.gene"
  | "variants.maxAf"
  | "variants.variant"
  | "variants.consequence"
  | "variants.protein"
  | "variants.gnomad"
  | "variants.clinvar"
  | "variants.classification"
  | "variants.review"
  | "variants.noneMatch"
  | "variants.loading"
  | "variants.previous"
  | "variants.next"
  | "quality.metricRecorded"
  | "quality.assessed"
  | "quality.noAssay"
  | "quality.value"
  | "quality.source"
  | "quality.recordMetric"
  | "quality.reviewNote"
  | "quality.assess"
  | "assays.title"
  | "assays.name"
  | "assays.version"
  | "assays.type"
  | "assays.rules"
  | "assays.status"
  | "assays.none"
  | "assays.new"
  | "assays.metric"
  | "assays.direction"
  | "assays.threshold"
  | "assays.minimum"
  | "assays.maximum"
  | "assays.severity"
  | "assays.removeRule"
  | "assays.addRule"
  | "assays.create"
  | "assays.created"
  | "assays.dir.MIN"
  | "assays.dir.MAX"
  | "assays.dir.RANGE"
  | "assays.dir.EXACT"
  | "nav.assays"
  | "panels.none"
  | "pedigree.colMember"
  | "pedigree.colRelationship"
  | "pedigree.colSex"
  | "pedigree.colStatus"
  | "pedigree.colSampled"
  | "pedigree.proband"
  | "pedigree.recordFamily"
  | "pedigree.recordHelp"
  | "pedigree.specimen"
  | "pedigree.notSampled"
  | "pedigree.addMember"
  | "pedigree.parent"
  | "pedigree.child"
  | "pedigree.addRelationship"
  | "pedigree.memberSaved"
  | "pedigree.relationshipSaved"
  | "settings.you"
  | "settings.ownRole"
  | "settings.confirmMemberChange"
  | "common.allowedRoles"
  | "cases.newCase"
  | "cases.continueIntake"
  | "cases.allCases"
  | "dashboard.colCase"
  | "dashboard.colStatus"
  | "dashboard.colAnalysis"
  | "dashboard.colSpecimens"
  | "dashboard.open"
  | "caseTabs.analysisVersion"
  | "caseAccess.member"
  | "caseAccess.role"
  | "caseTabs.overview"
  | "caseTabs.clinical"
  | "caseTabs.family"
  | "caseTabs.analysis"
  | "caseTabs.quality"
  | "caseTabs.triage"
  | "caseTabs.variants"
  | "caseTabs.review"
  | "caseTabs.reportability"
  | "caseTabs.report"
  | "caseTabs.audit"
  | "caseTabs.allCases"
  | "caseTabs.label"
  | "caseTabs.urgent"
  | "caseTabs.markUrgent"
  | "caseTabs.priorityHelp"
  | "caseTabs.queuePlace"
  | "caseTabs.archive"
  | "caseTabs.archived"
  | "caseTabs.archivedHelp"
  | "caseTabs.archiveConfirm"
  | "navGroups.work"
  | "navGroups.laboratory"
  | "workspace.productName"
  | "cases.validationInProgress"
  | "workspace.candidatesInScope"
  | "policies.eyebrow"
  | "policies.title"
  | "policies.loadFailed"
  | "policies.saved"
  | "policies.saveFailed"
  | "policies.versionRequired"
  | "policies.lastPipeline"
  | "policies.removeReasonPrompt"
  | "policies.callerPipelines"
  | "policies.callerProfile"
  | "policies.callerVersion"
  | "policies.acceptedDeviations"
  | "policies.anyVersion"
  | "policies.remove"
  | "policies.noPipelines"
  | "policies.deviationField"
  | "policies.deviationStatus"
  | "policies.sop"
  | "policies.reason"
  | "policies.approvePipeline"
  | "policies.candidateScope"
  | "policies.defaultScope"
  | "policies.scopeMode"
  | "policies.scopeClinical"
  | "policies.scopeAll"
  | "policies.maxAf"
  | "policies.approveScope"
  | "policies.history"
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
  | "workspace.pageError"
  | "workspace.pageErrorHelp"
  | "workspace.pageErrorRetry"
  | "workspace.ownEvidence"
  | "workspace.ownEvidenceHelp"
  | "workspace.ownEvidenceType"
  | "workspace.ownEvidenceSource"
  | "workspace.ownEvidenceStatement"
  | "workspace.ownEvidenceSave"
  | "workspace.ownEvidenceSaved"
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
  | "cases.sameFileTitle"
  | "cases.sameFileExplain"
  | "cases.callerReviewExplain"
  | "cases.callerReviewAccept"
  | "cases.callerReviewSopPrompt"
  | "cases.callerReviewRecorded"
  | "workspace.cancelAnalysis"
  | "workspace.downloadFhir"
  | "workspace.resumeAnalysis"
  | "workspace.resumeAnalysisHelp"
  | "workspace.analysisResumed"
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
  | "workspace.uploading"
  | "labImport.open"
  | "labImport.title"
  | "labImport.help"
  | "labImport.notConfigured"
  | "labImport.importing"
  | "labImport.close"
  | "labImport.up"
  | "labImport.empty"
  | "labImport.import"
  | "workspace.reviewNoAccess"
  | "workspace.reviewNoAccessHint"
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
  | "cases.addSpecimen"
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
  | "review.awaiting"
  | "review.awaitingHelp"
  | "review.suggested"
  | "review.suggestedNone"
  | "review.awaitingMore"
  | "review.adviceFailed"
  | "review.othersFailed"
  | "draft.unclear"
  | "draft.frequencyAll"
  | "draft.gnomadWarns"
  | "draft.notRead"
  | "draft.button"
  | "draft.help"
  | "draft.replace"
  | "draft.oneCopy"
  | "draft.twoCopies"
  | "draft.variant"
  | "draft.effect"
  | "draft.frequency"
  | "draft.absent"
  | "draft.notListed"
  | "draft.clinvar"
  | "draft.mother"
  | "draft.father"
  | "draft.both"
  | "draft.newConfirmed"
  | "draft.newOpen"
  | "draft.motherOnly"
  | "draft.fatherOnly"
  | "draft.scores"
  | "draft.disease"
  | "draft.findings"
  | "draft.criteria"
  | "draft.class"
  | "review.othersTold"
  | "reanalysis.change.LAB_CLASS"
  | "agreement.title"
  | "agreement.lead"
  | "agreement.show"
  | "agreement.none"
  | "agreement.counted"
  | "agreement.criterion"
  | "agreement.share"
  | "agreement.same"
  | "agreement.other_strength"
  | "agreement.rejected"
  | "agreement.not_looked_at"
  | "agreement.added"
  | "agreement.help"
  | "known.title"
  | "reanalysis.moreChanges"
  | "reanalysis.change.NOW_DISEASE_CAUSING"
  | "reanalysis.change.NO_LONGER_DISEASE_CAUSING"
  | "reanalysis.change.MORE_COMMON"
  | "reanalysis.change.RARE_NOW"
  | "reanalysis.change.EFFECT"
  | "reanalysis.change.SCORE"
  | "reanalysis.change.NAME"
  | "reanalysis.change.GENE_DISEASE"
  | "reanalysis.change.NEW_DISEASE"
  | "reanalysis.change.HGMD"
  | "reanalysis.change.FINDING_FITS"
  | "reanalysis.change.TERM"
  | "review.secondFault"
  | "review.nextTitle"
  | "review.nextPoints"
  | "review.nextAccept"
  | "review.nextParents"
  | "review.nextHelp"
  | "review.clinvarDiffers"
  | "review.clinvarDiffersAsk"
  | "reanalysis.changedOf"
  | "reanalysis.changedHelp"
  | "reanalysis.onlyChanged"
  | "reanalysis.noneChanged"
  | "nav.knownPatients"
  | "known.kicker"
  | "known.lead"
  | "known.list"
  | "known.listHelp"
  | "known.file"
  | "known.compare"
  | "known.wrongLines"
  | "known.summary"
  | "known.foundOf"
  | "known.sameSide"
  | "known.meaning"
  | "known.case"
  | "known.variant"
  | "known.expected"
  | "known.result"
  | "known.place"
  | "known.approved"
  | "known.agreement"
  | "known.download"
  | "known.print"
  | "known.agree.SAME"
  | "known.agree.SAME_SIDE"
  | "known.agree.DIFFERENT"
  | "known.agree.OPPOSITE"
  | "known.status.FOUND"
  | "known.status.FOUND_NOT_A_CANDIDATE"
  | "known.status.NOT_FOUND"
  | "known.status.SEVERAL_FOUND"
  | "known.status.CASE_NOT_FOUND"
  | "known.status.NOT_ANALYZED"
  | "known.status.CLASS_NOT_UNDERSTOOD"
  | "known.status.VARIANT_NOT_UNDERSTOOD"
  | "known.status.NEGATIVE"
  | "review.twoCopies"
  | "review.suggestTitle"
  | "review.suggestHelp"
  | "review.suggestNoStrength"
  | "review.suggestCheck"
  | "review.suggestUse"
  | "review.suggestFilled"
  | "license.trial"
  | "get.custom"
  | "get.wish"
  | "get.wishExample"
  | "terms.title"
  | "terms.acceptLaboratory"
  | "terms.accept"
  | "terms.openPage"
  | "terms.privacy"
  | "get.title"
  | "get.lead"
  | "get.plan"
  | "get.trial"
  | "get.send"
  | "get.copy"
  | "license.usage"
  | "license.users"
  | "license.analyses"
  | "audit.downloadList"
  | "audit.downloadAll"
  | "audit.csvTime"
  | "audit.csvWhat"
  | "audit.csvWho"
  | "audit.csvReason"
  | "audit.csvBefore"
  | "audit.csvAfter"
  | "audit.csvVersion"
  | "workspace.findInPubmed"
  | "review.onlyReviewer"
  | "caseTabs.someone"
  | "caseTabs.otherChanged"
  | "caseTabs.otherChangedHelp"
  | "caseTabs.showNow"
  | "role.readOnly"
  | "role.eraseOnly"
  | "panels.badFile"
  | "storage.oldReading"
  | "storage.usedShare"
  | "storage.freeOf"
  | "storage.almostFull"
  | "storage.sameDisk"
  | "storage.yourFiles"
  | "storage.measured"
  | "storage.renewed"
  | "settings.fileNotRead"
  | "review.needsGenotypes"
  | "review.saveText"
  | "review.saveTextHelp"
  | "review.textSaved"
  | "quality.coverageFormat"
  | "dataSources.nothingNewerSoFar"
  | "dataSources.ownPopulation"
  | "dataSources.noVersion"
  | "dataSources.stopUsing"
  | "dataSources.stopHelp"
  | "review.calculatedUsed"
  | "dataSources.note.DAILY"
  | "dataSources.newestInUse"
  | "dataSources.newestIs"
  | "dataSources.note.FIXED"
  | "dataSources.note.RULES_PAGE"
  | "dataSources.note.OWN_FILE"
  | "dataSources.note.LICENSED_PUBLISHER"
  | "dataSources.note.SAME_FREQUENCIES"
  | "dataSources.note.NEEDS_SIRALOOM_UPDATE"
  | "dataSources.use.lab_population"
  | "dataSources.ownFile"
  | "dataSources.scoresTitle"
  | "dataSources.scoresHelp"
  | "dataSources.score.AlphaMissense"
  | "dataSources.score.REVEL"
  | "dataSources.score.SpliceAI"
  | "dataSources.score.CADD"
  | "dataSources.useScore"
  | "dataSources.problem.NOT_FOUND"
  | "dataSources.scoreDownload"
  | "dataSources.publisherPage"
  | "dataSources.scoresNeedVep"
  | "dataSources.scoresRunning"
  | "dataSources.scoresApply"
  | "dataSources.scoresApplyHelp"
  | "license.endsSoon"
  | "license.ended"
  | "review.asideAlone"
  | "reanalysis.included"
  | "review.pointsDiffer"
  | "workspace.stepProgress"
  | "review.linkEvidenceCount"
  | "review.knownInClinvar"
  | "settings.programVersion"
  | "review.asideListNewest"
  | "review.asideNoDisease"
  | "review.asideNoDiseaseHelp"
  | "cases.noneWhy"
  | "generalRules.score"
  | "generalRules.scoreInstalled"
  | "generalRules.scoreMissing"
  | "dataSources.askPublishers"
  | "dataSources.asking"
  | "dataSources.nothingNewer"
  | "dataSources.publishersNotReached"
  | "dataSources.publisherNotReached"
  | "dataSources.newerOffered"
  | "dataSources.downloadNow"
  | "dataSources.step.DOWNLOADING_RELEASE"
  | "website.signInTitle"
  | "website.signInBody"
  | "website.askTrial"
  | "review.ofRelative"
  | "findings.none"
  | "findings.waiting"
  | "findings.why"
  | "findings.open"
  | "workspace.fileToAccept"
  | "workspace.addFirstFile"
  | "assays.otherwise"
  | "license.licensedTo"
  | "license.testCopy"
  | "license.none"
  | "review.classNeedsPerson"
  | "workspace.fileBeingMade"
  | "workspace.openReviewSteps"
  | "workspace.allCriteria"
  | "triage.showMore"
  | "common.serverNotReached"
  | "storage.title"
  | "storage.noQuota"
  | "storage.checkOn"
  | "storage.checkOff"
  | "review.steps"
  | "review.step.patient"
  | "review.step.evidence"
  | "review.step.criteria"
  | "review.step.decision"
  | "review.step.all"
  | "review.stepBack"
  | "review.stepNext"
  | "review.filterList"
  | "dataSources.installAll"
  | "dataSources.installAllHelp"
  | "dataSources.approveAll"
  | "dataSources.approveAllHelp"
  | "dataSources.lookAtFirst"
  | "settings.set"
  | "settings.default"
  | "settings.tab.people"
  | "settings.tab.interpretation"
  | "settings.tab.files"
  | "settings.tab.security"
  | "settings.tab.reports"
  | "settings.tab.connections"
  | "settings.tab.about"
  | "common.comma"
  | "workspace.fromFile"
  | "workspace.fileMadeWith"
  | "integration.directorApproves"
  | "review.asideChooseYourself"
  | "caseTabs.stillRunning"
  | "caseTabs.notFinished"
  | "caseTabs.nowFinished"
  | "caseTabs.showResults"
  | "casePanels.title"
  | "casePanels.help"
  | "casePanels.none"
  | "cases.specimenSaved"
  | "cases.patientSpecimen"
  | "cases.patientSpecimenHelp"
  | "policies.directorOnly"
  | "generalRules.title"
  | "generalRules.lead"
  | "generalRules.notApproved"
  | "generalRules.rule"
  | "generalRules.inUse"
  | "generalRules.published"
  | "generalRules.source"
  | "generalRules.atLeast"
  | "generalRules.alleles"
  | "generalRules.about.BA1"
  | "generalRules.about.PM2"
  | "generalRules.about.PP3"
  | "generalRules.about.BP4"
  | "generalRules.pm2Frequency"
  | "generalRules.pm2Alleles"
  | "generalRules.pm2Own"
  | "generalRules.others"
  | "generalRules.approve"
  | "generalRules.done"
  | "specs.allTitle"
  | "specs.from"
  | "specs.to"
  | "specs.addInterval"
  | "specs.yes"
  | "nav.manual"
  | "reads.open"
  | "reads.title"
  | "reads.blocked"
  | "reads.igv"
  | "reads.failed"
  | "policies.readViewer"
  | "policies.readViewerDefault"
  | "policies.readViewerHelp"
  | "policies.readViewerAddress"
  | "policies.approveReadViewer"
  | "cases.movedTitle"
  | "cases.movedExplain"
  | "cases.movedCount"
  | "cases.movedReference"
  | "cases.movedAside"
  | "cases.movedUnseen"
  | "cases.movedOriginal"
  | "cases.movedAsideFile"
  | "cases.build37Help"
  | "account.email"
  | "account.emailHelp"
  | "account.emailNotSetUp"
  | "account.emailWanted"
  | "account.emailOn"
  | "account.emailOff"
  | "settings.emailTitle"
  | "settings.emailState"
  | "settings.emailMissing"
  | "settings.emailTest"
  | "settings.emailSent"
  | "nav.erasures"
  | "erase.kicker"
  | "erase.title"
  | "erase.intro"
  | "erase.law"
  | "erase.elsewhere"
  | "erase.noCase"
  | "erase.case"
  | "erase.analyses"
  | "erase.files"
  | "erase.signed"
  | "erase.working"
  | "erase.type"
  | "erase.why"
  | "erase.choose"
  | "erase.passwordHelp"
  | "erase.button"
  | "erase.started"
  | "erase.list"
  | "erase.listHelp"
  | "erase.check"
  | "erase.find"
  | "erase.none"
  | "erase.when"
  | "erase.who"
  | "erase.state"
  | "erase.removed"
  | "erase.rows"
  | "erase.filesWord"
  | "erase.entries"
  | "erase.failed"
  | "signing.password"
  | "signing.passwordHelp"
  | "account.kicker"
  | "account.title"
  | "account.failed"
  | "account.passwordsDiffer"
  | "account.passwordChanged"
  | "account.secondOn"
  | "account.secondOffDone"
  | "account.secondRequired"
  | "account.external"
  | "account.password"
  | "account.current"
  | "account.new"
  | "account.again"
  | "account.change"
  | "account.second"
  | "account.secondHelp"
  | "account.isOn"
  | "account.isOff"
  | "account.codesLeft"
  | "account.recovery"
  | "account.recoveryHelp"
  | "account.setUp"
  | "account.scan"
  | "account.enter"
  | "account.qr"
  | "account.byHand"
  | "account.code"
  | "account.codeOrRecovery"
  | "account.switchOn"
  | "account.switchOff"
  | "policies.signIn"
  | "policies.signInDefault"
  | "policies.passwordAtSigning"
  | "policies.secondRequired"
  | "policies.approveSignIn"
  | "quality.identical"
  | "policies.scopeUtr"
  | "policies.readLimits"
  | "policies.readLimitsDefault"
  | "limits.title"
  | "limits.intro"
  | "limits.defaultIsNotAValidation"
  | "limits.whatItDecides"
  | "limits.value"
  | "limits.whoChoseIt"
  | "limits.validation"
  | "limits.fixedByStandard"
  | "limits.setByLaboratory"
  | "limits.programDefault"
  | "limits.setElsewhere"
  | "limits.notHere"
  | "limits.defaultWas"
  | "limits.approve"
  | "limits.saved"
  | "limits.saveFailed"
  | "limits.loadFailed"
  | "limits.groupCnv"
  | "limits.groupMito"
  | "limits.groupChromosome"
  | "limits.groupIdentity"
  | "limits.groupGeneCopies"
  | "limits.groupRepeats"
  | "limits.groupRearrangement"
  | "limits.groupSnv"
  | "limits.groupOther"
  | "settings.tab.limits"
  | "validation.title"
  | "validation.intro"
  | "validation.softwareDoesNotDecide"
  | "validation.none"
  | "validation.study"
  | "validation.studyTitle"
  | "validation.status"
  | "validation.statusDRAFT"
  | "validation.statusAPPROVED"
  | "validation.statusWITHDRAWN"
  | "validation.whatItConcluded"
  | "validation.document"
  | "validation.openReport"
  | "validation.approveThis"
  | "validation.sign"
  | "validation.withdraw"
  | "validation.approved"
  | "validation.withdrawn"
  | "validation.written"
  | "validation.writeNew"
  | "validation.saveDraft"
  | "validation.draftIsNotApproved"
  | "validation.replacesAnother"
  | "validation.analysis"
  | "validation.author"
  | "validation.siraloomVersion"
  | "validation.caller"
  | "validation.build"
  | "validation.intendedUse"
  | "validation.notValidatedFor"
  | "validation.comparison"
  | "validation.materials"
  | "validation.material"
  | "validation.version"
  | "validation.source"
  | "validation.regions"
  | "validation.samples"
  | "validation.note"
  | "validation.agreements"
  | "validation.variantType"
  | "validation.expected"
  | "validation.found"
  | "validation.wrongGenotype"
  | "validation.extra"
  | "validation.repeats"
  | "validation.repeatKind"
  | "validation.compared"
  | "validation.same"
  | "validation.detection"
  | "validation.level"
  | "validation.replicates"
  | "validation.detected"
  | "validation.deviations"
  | "validation.confirmationPolicy"
  | "validation.addRow"
  | "validation.removeRow"
  | "validation.loadFailed"
  | "validation.saveFailed"
  | "validation.reportFailed"
  | "validation.laneSnv"
  | "validation.laneCnv"
  | "validation.laneMito"
  | "validation.laneGeneCopies"
  | "validation.laneRepeats"
  | "validation.laneRearrangements"
  | "validation.laneChromosomes"
  | "validation.laneMedicines"
  | "validation.laneOther"
  | "settings.tab.validation"
  | "policies.readDepth"
  | "policies.readDepthOne"
  | "policies.readQuality"
  | "policies.readFraction"
  | "policies.approveReadLimits"
  | "review.reads"
  | "review.readsOf"
  | "policies.lofClinGen"
  | "policies.lofClinGenHelp"
  | "policies.lofRecessive"
  | "policies.lofNone"
  | "integration.onlyProblems"
  | "integration.noProblems"
  | "order.cancelled"
  | "order.cancelledOn"
  | "order.cancelReason"
  | "order.cancelledHelp"
  | "order.continue"
  | "order.continueAsk"
  | "integration.connection"
  | "integration.line"
  | "integration.lineOff"
  | "integration.lineAnswers"
  | "integration.lineSilent"
  | "integration.lineKeyInvalid"
  | "integration.lineFrom"
  | "integration.lineEncrypted"
  | "integration.linePlain"
  | "integration.resultHosts"
  | "integration.resultHostsNone"
  | "workspace.preparingStep"
  | "workspace.reanalysisEarlier"
  | "workspace.reanalysisCoversAll"
  | "integration.changeCodes"
  | "integration.removeCode"
  | "dataSources.replaced"
  | "dataSources.replacedHelp"
  | "dataSources.replacedInUse"
  | "dataSources.removeFiles"
  | "dataSources.removeReason"
  | "dataSources.removeConfirm"
  | "dataSources.freed"
  | "reanalysis.search"
  | "reanalysis.searchButton"
  | "reanalysis.waitingCount"
  | "reanalysis.shownCount"
  | "reanalysis.more"
  | "review.familyPending"
  | "triage.familyPending"
  | "triage.familyFailed"
  | "triage.openFamily"
  | "review.followupDone"
  | "review.followupCancel"
  | "review.followupChanged"
  | "triage.parentsDoNotFit"
  | "candidates.part.known"
  | "facts.classification"
  | "facts.reviewStatus"
  | "facts.condition"
  | "facts.submitter"
  | "facts.hgmdClass"
  | "facts.rankscore"
  | "facts.accession"
  | "facts.disease"
  | "facts.inheritance"
  | "facts.validity"
  | "facts.diseaseId"
  | "facts.panel"
  | "facts.matches"
  | "facts.noMatches"
  | "sourceUse.title"
  | "sourceUse.help"
  | "sourceUse.source"
  | "sourceUse.asked"
  | "sourceUse.answered"
  | "sourceUse.USED"
  | "sourceUse.NOT_ASKED"
  | "sourceUse.NO_ANSWER"
  | "sourceUse.FAILED"
  | "review.databases"
  | "review.databasesNone"
  | "review.singleSubmissions"
  | "review.gateNotAssessed"
  | "common.fingerprint"
  | "review.secondaryPolicyNeeded"
  | "policies.ranking"
  | "policies.rankingHelp"
  | "policies.rankingDefault"
  | "policies.rankingMode"
  | "policies.rankingAll"
  | "policies.rankingHuman"
  | "policies.approveRanking"
  | "operations.otherRoles"
  | "resources.checkFirst"
  | "review.fStatus"
  | "review.fMethod"
  | "review.fResult"
  | "review.fLaboratory"
  | "review.fAccession"
  | "review.fAction"
  | "review.fDue"
  | "review.fPolicy"
  | "review.fPolicyVersion"
  | "review.fConsent"
  | "review.fDisposition"
  | "review.fStrength"
  | "reports.decisionCount"
  | "reports.reportableCount"
  | "review.unconfirmed"
  | "review.unconfirmedAsk"
  | "pedigree.genotypesMerged"
  | "pedigree.genotypesNotExamined"
  | "quality.recordsSplit"
  | "phenotypeIntake.orderSection"
  | "phenotypeIntake.orderHelp"
  | "phenotypeIntake.orderDiagnoses"
  | "cases.specimenUnnamed"
  | "cases.completeOrdered"
  | "cases.completeSpecimen"
  | "review.openLofList"
  | "quality.checkGate"
  | "workspace.signElsewhere"
  | "workspace.openReportability"
  | "caseTabs.onlyPanel"
  | "caseTabs.onlyPanelHelp"
  | "caseTabs.changed.GENE_PANEL"
  | "policies.basis"
  | "policies.criteriaForGene"
  | "policies.code.PP2"
  | "policies.code.BP1"
  | "policies.code.BS2"
  | "policies.code.PM1"
  | "policies.pp2bp1"
  | "policies.bs2Inheritance"
  | "policies.bs2AR"
  | "policies.bs2AD"
  | "policies.bs2Minimum"
  | "policies.pm1Regions"
  | "policies.listWaiting"
  | "policies.listApproved"
  | "policies.findGene"
  | "policies.findMore"
  | "panels.genesStored"
  | "panels.renamed"
  | "panels.removedFromCase"
  | "panels.currentCase"
  | "panels.greenOfAll"
  | "panels.ownPanel"
  | "panels.removeFromCase"
  | "panels.showGenes"
  | "panels.level3"
  | "panels.level2"
  | "panels.level1"
  | "panels.level0"
  | "panels.keepUnknown"
  | "reports.stillNeeded"
  | "review.asideBefore"
  | "review.asideEvidenceChanged"
  | "review.asideAsBefore"
  | "review.asideAsBeforeHelp"
  | "review.technicalDetails"
  | "reports.comment"
  | "reports.commentHelp"
  | "reports.messageSigned"
  | "qcMetric.mean_genome_coverage"
  | "workspace.waitsForSignature"
  | "workspace.workingFiles"
  | "phenotypeIntake.moreDetail"
  | "phenotypeIntake.remove"
  | "phenotypeIntake.removeReason"
  | "phenotypeIntake.removed"
  | "reports.negative"
  | "reports.negativeHelp"
  | "reports.signoutWaits"
  | "caseTabs.changed"
  | "caseTabs.changed.PHENOTYPES"
  | "caseTabs.changed.FAMILY"
  | "caseTabs.changed.REFERRAL"
  | "caseTabs.changedHelp"
  | "caseTabs.changedStart"
  | "quality.sexNotKnown"
  | "quality.changeValues"
  | "quality.enterValues"
  | "qcMetric.mean_target_coverage"
  | "qcMetric.mean_coverage"
  | "qcMetric.contamination_pct"
  | "qcMetric.pct_duplicate_reads"
  | "qcMetric.pct_target_bases"
  | "qcMetric.pct_genome_bases"
  | "variants.noCandidates"
  | "review.nothingToClassify"
  | "workspace.startHere"
  | "workspace.fileToAnalyse"
  | "workspace.selectFile"
  | "workspace.noFileYet"
  | "workspace.addFile"
  | "policies.caseAccess"
  | "policies.caseAccessDefault"
  | "policies.caseAccessMode"
  | "policies.caseAccessAssigned"
  | "policies.caseAccessAll"
  | "policies.approveCaseAccess"
  | "caseAccess.openToMembers"
  | "cases.noSampleInFile"
  | "cases.readSampleName"
  | "cases.readSampleHelp"
  | "cases.samplesInFile"
  | "cases.uploadPicked"
  | "callerAcceptance.title"
  | "callerAcceptance.waiting"
  | "callerAcceptance.explain"
  | "callerAcceptance.sop"
  | "callerAcceptance.reason"
  | "callerAcceptance.all"
  | "callerAcceptance.accept"
  | "callerAcceptance.reject"
  | "fileCheck.caller"
  | "fileCheck.samples"
  | "fileCheck.records"
  | "fileCheck.build"
  | "fileCheck.format"
  | "fileCheck.technical"
  | "work.waitingDirector"
  | "expertPanels.completed"
  | "cutoffs.manualList"
  | "expertPanels.title"
  | "expertPanels.lead"
  | "expertPanels.imported"
  | "expertPanels.genes"
  | "expertPanels.waiting"
  | "expertPanels.inUse"
  | "expertPanels.fromInternet"
  | "expertPanels.fromCopy"
  | "expertPanels.reading"
  | "expertPanels.added"
  | "expertPanels.notRead"
  | "expertPanels.reason"
  | "expertPanels.reference"
  | "expertPanels.approve"
  | "expertPanels.approving"
  | "expertPanels.approvedNow"
  | "expertPanels.flagged"
  | "expertPanels.working"
  | "expertPanels.notInUse"
  | "expertPanels.openReference"
  | "reanalysis.case"
  | "reanalysis.analysis"
  | "reanalysis.notNeeded"
  | "reanalysis.notNeededReason"
  | "reanalysis.confirmNotNeeded"
  | "reanalysis.cancel"
  | "reanalysis.declined"
  | "resources.advanced"
  | "resources.advancedHelp"
  | "dataSources.title"
  | "dataSources.help"
  | "dataSources.folder"
  | "dataSources.noFolder"
  | "dataSources.truncated"
  | "dataSources.loading"
  | "dataSources.lookAgain"
  | "dataSources.need.REQUIRED"
  | "dataSources.need.RECOMMENDED"
  | "dataSources.need.OPTIONAL"
  | "dataSources.licence"
  | "dataSources.inUse"
  | "dataSources.notInstalled"
  | "dataSources.newRelease"
  | "dataSources.install"
  | "dataSources.cancel"
  | "dataSources.scoresRead"
  | "dataSources.use.reference"
  | "dataSources.use.vep"
  | "dataSources.use.gnomad"
  | "dataSources.use.clingen_rules"
  | "dataSources.use.clinvar"
  | "dataSources.use.hpo"
  | "dataSources.use.hpoa"
  | "dataSources.use.clingen_validity"
  | "dataSources.use.omim"
  | "dataSources.use.hgmd"
  | "dataSources.use.exomiser"
  | "dataSources.chooseFile"
  | "dataSources.noFile"
  | "dataSources.getFile"
  | "dataSources.fromInternet"
  | "dataSources.ownRules"
  | "dataSources.release"
  | "dataSources.licenceReference"
  | "dataSources.licenceExample"
  | "dataSources.scores"
  | "dataSources.noScores"
  | "dataSources.problem.INDEX_MISSING"
  | "dataSources.problem.FILE_MISSING"
  | "dataSources.problem.CHECKSUM_FILE_MISSING"
  | "dataSources.problem.EXOMISER_PARTS_MISSING"
  | "dataSources.step.CHECKING_FILES"
  | "dataSources.step.UNPACKING"
  | "dataSources.step.DOWNLOADING"
  | "dataSources.step.BUILDING_REFERENCE"
  | "dataSources.step.COPYING"
  | "dataSources.step.CHECKING"
  | "dataSources.startedAt"
  | "dataSources.mayLeave"
  | "dataSources.failed"
  | "dataSources.readyToApprove"
  | "dataSources.installedBy"
  | "dataSources.replaces"
  | "dataSources.replacesHelp"
  | "dataSources.reason"
  | "dataSources.reasonExample"
  | "dataSources.approve"
  | "dataSources.refuse"
  | "dataSources.directorApproves"
  | "workspace.reanalysisWhy"
  | "workspace.reanalysisWhyPlaceholder"
  | "quality.earlierHelp"
  | "quality.earlierCopy"
  | "quality.earlierCopied"
  | "review.saved.ACCEPT"
  | "review.saved.MODIFY"
  | "review.saved.REJECT"
  | "review.earlierTitle"
  | "review.earlierCases"
  | "review.earlierSameCase"
  | "review.earlierUse"
  | "review.earlierUsed"
  | "review.earlierReason"
  | "review.earlier"
  | "workspace.anotherFile"
  | "settings.invitationRevoked"
  | "settings.pendingInvitations"
  | "settings.validUntil"
  | "policies.lofGene"
  | "policies.lofBasis"
  | "policies.lofReference"
  | "policies.lofAdd"
  | "integration.testCode"
  | "integration.testProfile"
  | "integration.addCode"
  | "cases.stage"
  | "cases.noPatientDetails"
  | "cases.vcfSample"
  | "workspace.noReportedFinding"
  | "cases.nextFollow"
  | "cases.nextProblem"
  | "cases.nextReview"
  | "cases.nextSign"
  | "cases.nextReport"
  | "cases.nextStart"
  | "cases.nextIntake"
  | "reports.outdatedHelp"
  | "reports.olderDraft"
  | "review.reopen"
  | "review.reopenHelp"
  | "review.reopened"
  | "audit.automatic"
  | "setup.stepsTitle"
  | "setup.done"
  | "setup.toDo"
  | "setup.stillMissing"
  | "setup.step.identity"
  | "setup.stepHelp.identity"
  | "setup.step.people"
  | "setup.stepHelp.people"
  | "setup.step.data"
  | "setup.stepHelp.data"
  | "setup.step.rules"
  | "setup.stepHelp.rules"
  | "setup.step.assay"
  | "setup.stepHelp.assay"
  | "setup.step.case"
  | "setup.stepHelp.case"
  | "setup.step.report"
  | "setup.stepHelp.report"
  | "waiting.review"
  | "waiting.reviewHelp"
  | "waiting.reports"
  | "waiting.reportsHelp"
  | "waiting.none"
  | "review.ownClass"
  | "review.recordClass"
  | "review.noEvidenceForClass"
  | "review.classRecorded"
  | "review.condition"
  | "review.conditionPlaceholder"
  | "review.conditionId"
  | "review.conditionInheritance"
  | "review.reportText"
  | "review.reportTextPlaceholder"
  | "review.recommendation"
  | "review.recommendationPlaceholder"
  | "review.conditionMissing"
  | "quality.checkAgain"
  | "quality.identityDone"
  | "quality.assayAttached"
  | "quality.numbersOnly"
  | "quality.chooseAssay"
  | "quality.attachAssay"
  | "quality.createAssay"
  | "quality.saveAndAssess"
  | "quality.otherMetric"
  | "quality.noCoverageYet"
  | "assays.whoMayEdit"
  | "assays.startHelp"
  | "review.noCriterionYet"
  | "review.asideChoose"
  | "review.asideRefused"
  | "review.asideTitle"
  | "review.asideHelp"
  | "review.asideReason"
  | "review.asideNote"
  | "review.asideChosen"
  | "review.asideAll"
  | "review.asideAllNeedsReason"
  | "review.asideList"
  | "review.asideBack"
  | "review.asideDone"
  | "review.asideUndone"
  | "review.aside.PHENOTYPE_DOES_NOT_FIT"
  | "review.aside.INHERITANCE_DOES_NOT_FIT"
  | "review.aside.NOT_ENOUGH_EVIDENCE"
  | "review.aside.LIKELY_NOT_DISEASE_CAUSING"
  | "review.aside.TECHNICAL_ARTEFACT"
  | "review.aside.OTHER"
  | "review.dismiss"
  | "review.editFamily"
  | "review.criteria.counting"
  | "review.criteria.judgement"
  | "review.criteria.notMet"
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
    "review.pending": "Pending",
    "review.inReview": "In review",
    "review.moreEvidence": "More evidence",
    "review.approved": "Approved",
    "review.pathogenic": "Pathogenic",
    "review.likelyPathogenic": "Likely pathogenic",
    "review.vus": "VUS",
    "review.likelyBenign": "Likely benign",
    "review.benign": "Benign",
    "review.report": "Report",
    "review.reviewDisposition": "Review",
    "review.doNotReport": "Do not report",
    "review.notDetermined": "Not determined",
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
    "review.inheritanceRecorded": "Inheritance assessment recorded. No ACMG strength assigned.",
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
    "cases.validationUploadHelp": "Validated against the uploaded file.",
    "cases.supportedFiles": "Supported:",
    "cases.originalArtifact": "The original file is kept unchanged.",
    "cases.indexPairing": "Expected pairing:",
    "cases.indexExtension": ".tbi or .csi",
    "cases.readyCheckHelp": "Review the case before analysis.",
    "cases.readyDetailText": "Primary VCF validated; genome build confirmed.",
    "cases.invalidPrimaryText": "Primary VCF failed validation.",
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
    "reports.messageEvaluate": "Reportability evaluated. Final dispositions require authorized review.",
    "reports.messageReason": "A reportability review reason is required.",
    "reports.messageFinalized": "Reportability disposition finalized and audited.",
    "reports.messageGenerate": "Draft created. Open the PDF, check it, then sign it below.",
    "reports.messageFinalize": "Sign-out recorded. The new final report supersedes the previous version.",
    "reports.messageSignoutReason": "Use the review reason field for report sign-out.",
    "reports.messageErrorEvaluate": "Unable to evaluate reportability.",
    "reports.messageErrorGenerate": "Unable to generate report.",
    "reports.messageErrorFinalize": "Report finalization failed.",
    "reports.messageRefreshFailed": "Action completed; status refresh failed.",
    "cases.refresh": "Refresh",
    "cases.orgHelp": "Created in your organization.",
    "cases.specimenHelp": "Register the specimen for this VCF.",
    "cases.uploadHelp": "VCF · VCF.GZ · VCF.BGZ",
    "cases.validationHelp": "Validated against the uploaded file.",
    "cases.indexHelp": "Optional TBI or CSI index for the primary VCF.",
    "cases.continue": "Continue",
    "cases.continueIndex": "Continue to index",
    "cases.skipIndex": "Skip index & review",
    "cases.openWorkspace": "Open analysis",
    "cases.openDossier": "Open case dossier",
    "cases.dossierTitle": "Case dossier",
    "cases.dossierNotFound": "This case could not be loaded.",
    "cases.dossierNoSpecimens": "No specimens are registered for this case.",
    "cases.dossierNoFiles": "No files are stored for this case yet.",
    "cases.dossierNoAnalyses": "No analyses have been created for this case.",
    "cases.dossierStartFromWorkspace": "Continue setup in the workspace.",
    "cases.dossierNoReports": "No reports are available for this case yet.",
    "cases.dossierReportsLead": "Reports by analysis and version, with signed hashes.",
    "cases.dossierSignedHash": "Signed SHA-256",
    "cases.dossierOpenReports": "Open report workflow",
    "cases.dossierProvenanceNote": "Full event history is available in Audit.",
    "cases.dossierReportsUnavailable": "Report records could not be loaded",
    "cases.dossierLargeDownloadRequiresStreaming": "Files over 512 MiB require a browser with streaming save-to-disk.",
    "cases.dossierDownloadComplete": "Download completed.",
    "workspace.updatedAt": "Last updated",
    "workspace.downloading": "Preparing download…",
    "cases.readyHelp": "Review the case before analysis.",
    "cases.readyDetail": "Primary VCF validated; genome build confirmed.",
    "cases.invalidPrimary": "Primary VCF failed validation.",
    "cases.chooseVcf": "Choose a VCF / VCF.GZ / VCF.BGZ file",
    "cases.chooseIndex": "Choose .tbi or .csi",
    "cases.expectedPairing": "Expected pairing: ",
    "cases.validationPassed": "Primary VCF validated; genome build confirmed.",
    "cases.eyebrow": "CASE INTAKE",
    "cases.title": "Cases",
    "cases.lead": "Case, specimen and VCF intake.",
    "cases.back": "Back to dashboard",
    "cases.registry": "CASE REGISTRY",
    "cases.existing": "Existing cases",
    "cases.registryHelp": "Select a case to continue.",
    "cases.none": "No cases found",
    "cases.createHelp": "Cases are stored in your organization.",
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
    "cases.addSpecimen": "Register another specimen (for example a parent in a trio)",
    "cases.typeUnspecified": "Type not specified",
    "cases.upload": "Upload variant dataset",
    "cases.reference": "Reference genome",
    "cases.index": "Add an index file (.tbi or .csi)",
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
    "cases.build": "Genome version",
    "cases.primaryValidation": "Primary validation",
    "cases.indexLabel": "Index",
    "cases.validatedSuccessfully": "validated successfully.",
    "cases.validationWarnings": "Warnings",
    "cases.sourceOnlyFormatFields": "Source-only FORMAT fields",
    "cases.sourceOnlyFormatFieldsPolicy": "Retained in the source VCF; not propagated to normalized records.",
    "cases.failedValidation": "was stored but failed validation.",
    "reports.eyebrow": "GOVERNED REPORTING",
    "reports.title": "Reports & sign-out",
    "reports.lead": "Reportability, versioned reports and sign-out.",
    "reports.analysisId": "Analysis ID",
    "reports.type": "Report type",
    "reports.clinical": "Clinical interpretation",
    "reports.analytical": "Complete analytical",
    "reports.evaluate": "Evaluate reportability",
    "reports.generate": "Generate draft",
    "reports.section": "REPORTABILITY",
    "reports.none": "No reportability decisions",
    "reports.help": "Evaluate the analysis to create reportability proposals.",
    "reports.human": "HUMAN REPORTABILITY REVIEW",
    "reports.noSelected": "No decision selected",
    "reports.selectHelp": "Select a reportability record.",
    "reports.variant": "Variant",
    "reports.disposition": "Disposition",
    "reports.reviewVersion": "Review version",
    "reports.policy": "POLICY RATIONALE",
    "reports.finalDisposition": "Final disposition",
    "reports.rationale": "Reviewer rationale",
    "reports.finalize": "Finalize reportability",
    "reports.versions": "REPORT VERSIONS",
    "reports.lineage": "Drafts and signed reports",
    "reports.noReports": "No reports generated",
    "reports.reportHelp": "Generate a clinical or analytical draft.",
    "reports.pdf": "PDF",
    "reports.signout": "Approve / sign out",
    "reports.authorizationChecking": "Checking your laboratory permissions…",
    "reports.authorizationUnavailable": "Your permissions could not be confirmed. Report actions are unavailable.",
    "reports.writeRoleHelp": "Requires case write access.",
    "reports.signoutRoleHelp": "Requires laboratory signatory role.",
    "audit.eyebrow": "GOVERNANCE · AUDIT",
    "audit.title": "Audit & provenance",
    "audit.lead": "Case history: workflow, evidence, review, reports and provenance.",
    "audit.open": "Open workspace",
    "audit.history": "CASE HISTORY",
    "audit.refresh": "Refresh",
    "audit.none": "No cases",
    "audit.help": "Create or load a case from the Cases page.",
    "audit.openCases": "Open cases",
    "audit.timeline": "TIMELINE",
    "audit.eventsNone": "No audit events",
    "audit.selectHelp": "Select a case that has recorded activity.",
    "review.eyebrow": "CLINICAL REVIEW",
    "review.title": "Clinical interpretation workspace",
    "review.lead": "Phenotype, family, evidence, classification and reportability per variant.",
    "review.open": "Open variant workspace",
    "review.analysisId": "Analysis ID",
    "review.status": "Review status",
    "review.classification": "Classification",
    "review.reportability": "Reportability",
    "review.refresh": "Refresh clinical queue",
    "review.queue": "CLINICAL QUEUE",
    "review.awaiting": "Waiting for your class",
    "review.awaitingHelp": "No class was recorded for these, because a person must decide. The class shown is what the criteria point to so far; it is not stored.",
    "review.suggested": "Suggested",
    "review.suggestedNone": "cannot be combined automatically",
    "review.awaitingMore": "Only the strongest are listed. The others are in the Variants tab.",
    "review.adviceFailed": "SIRALOOM could not calculate all of its suggestions for this variant. Something can be missing here; decide without them and tell your administrator.",
    "review.othersFailed": "Other patients with this variant could not be looked up. Search for them yourself and tell your administrator.",
    "draft.unclear": "The patient's genotype for the variant {v} is not clear.",
    "draft.frequencyAll": "Its frequency in gnomAD is {f}.",
    "draft.gnomadWarns": "gnomAD lists it, but warns about the quality at this position, so its frequency is not certain.",
    "draft.notRead": "gnomAD did not read this position well, so its frequency is not known.",
    "draft.button": "Write a draft",
    "draft.help": "Writes the stored facts in the language of this page. Read it, correct it and add your conclusion.",
    "draft.replace": "Replace the text you have written with a draft?",
    "draft.oneCopy": "The patient has one copy of the variant {v}.",
    "draft.twoCopies": "The patient has two copies of the variant {v}.",
    "draft.variant": "The variant {v} was found.",
    "draft.effect": "Effect: {e}.",
    "draft.frequency": "Its highest frequency in a population group of gnomAD is {f}.",
    "draft.absent": "It was not found in gnomAD.",
    "draft.notListed": "It is not listed in gnomAD.",
    "draft.clinvar": "ClinVar lists it as {c} ({s}).",
    "draft.mother": "It was inherited from the mother.",
    "draft.father": "It was inherited from the father.",
    "draft.both": "Both parents have it.",
    "draft.newConfirmed": "It was not found in either parent, and the genotypes of the family fit the parents (de novo).",
    "draft.newOpen": "It was not found in either parent; the parents are not confirmed.",
    "draft.motherOnly": "The mother has it; the father was not tested.",
    "draft.fatherOnly": "The father has it; the mother was not tested.",
    "draft.scores": "Prediction scores: {s}.",
    "draft.disease": "ClinGen rates the link between {g} and {d} as {c}.",
    "draft.findings": "{n} of {m} findings of the patient are listed for {d}: {l}.",
    "draft.criteria": "ACMG/AMP criteria: {l}.",
    "draft.class": "Class: {c}.",
    "review.othersTold": "{n} finished cases of other patients with this variant are now in the Reanalysis inbox.",
    "reanalysis.change.LAB_CLASS": "New class in your laboratory",
    "agreement.title": "How often did you agree with SIRALOOM?",
    "agreement.lead": "Counted from the classes your laboratory approved. Only numbers, no patients.",
    "agreement.show": "Show our numbers",
    "agreement.none": "No class has been approved yet.",
    "agreement.counted": "{v} approved variants in {c} cases. Your class compared with the class from the automatic criteria alone:",
    "agreement.criterion": "Criterion",
    "agreement.share": "Agreed",
    "agreement.same": "Accepted",
    "agreement.other_strength": "Other strength",
    "agreement.rejected": "Rejected",
    "agreement.not_looked_at": "Not looked at",
    "agreement.added": "Added by you",
    "agreement.help": "“Agreed” is the share of accepted proposals among those a person decided on. “Not looked at” counts proposals that nobody accepted or rejected before the class was approved. A few variants say little.",
    "known.title": "Test with known patients",
    "reanalysis.moreChanges": "{n} more changes",
    "reanalysis.change.NOW_DISEASE_CAUSING": "ClinVar now lists it as disease-causing",
    "reanalysis.change.NO_LONGER_DISEASE_CAUSING": "ClinVar no longer lists it as disease-causing",
    "reanalysis.change.MORE_COMMON": "More common than thought",
    "reanalysis.change.RARE_NOW": "Rarer than thought",
    "reanalysis.change.EFFECT": "Other effect on the gene",
    "reanalysis.change.SCORE": "Prediction score changed",
    "reanalysis.change.NAME": "Other name of the variant",
    "reanalysis.change.GENE_DISEASE": "ClinGen: link between gene and disease",
    "reanalysis.change.NEW_DISEASE": "OMIM: new disease for this gene",
    "reanalysis.change.HGMD": "HGMD class",
    "reanalysis.change.FINDING_FITS": "A finding of the patient is now listed for",
    "reanalysis.change.TERM": "The term for a finding changed",
    "review.secondFault": "A second fault may be hidden",
    "review.nextTitle": "What would change the class",
    "review.nextPoints": "Points missing for “{c}”: {n} (points scale).",
    "review.nextAccept": "With {k} the class is “{c}”.",
    "review.nextParents": "Test the parents: if neither has the variant and both are confirmed, the class can be “{c}”.",
    "review.nextHelp": "Calculated with the rules of this case. Accept a criterion only when it is true, not to reach a class.",
    "review.clinvarDiffers": "ClinVar says “{a}” ({s}). Your class is “{b}”. Check the evidence and write the reason.",
    "review.clinvarDiffersAsk": "Your class differs from ClinVar. Is the reason written, and do you want to approve?",
    "reanalysis.changedOf": "The new data changed something in {n} of {m} compared cases.",
    "reanalysis.changedHelp": "Compared: every source except a new genome reference and new rules, which concern all cases listed for them. Variants that point to harmless are not compared, so small changes are possible in the other cases.",
    "reanalysis.onlyChanged": "Show only these cases",
    "reanalysis.noneChanged": "Compared: nothing important changed for this patient.",
    "nav.knownPatients": "Check SIRALOOM",
    "known.kicker": "VERIFICATION",
    "known.lead": "Enter cases whose answer you already know. SIRALOOM shows whether it finds the same. Nothing is changed or stored; download the result for your records.",
    "known.list": "One line for each answer: case; variant; class",
    "known.listHelp": "Variant: gene and change (ASXL1 c.1210C>T) or position in GRCh38 (20-32433408-C-T). Class: P, LP, VUS, LB, B, or NEGATIVE for a case without a finding.",
    "known.file": "Open a file (CSV)",
    "known.compare": "Compare",
    "known.wrongLines": "Three parts are needed: case; variant; class. Check these lines:",
    "known.summary": "Result",
    "known.foundOf": "Known variants found",
    "known.sameSide": "Same meaning",
    "known.meaning": "The class under “SIRALOOM” comes from its automatic criteria alone, before any decision of a person. “Uncertain” is common there, because family, literature and experiments need a person.",
    "known.case": "Case",
    "known.variant": "Variant",
    "known.expected": "Known class",
    "known.result": "Result",
    "known.place": "Place in the list",
    "known.approved": "Approved class",
    "known.agreement": "Agreement",
    "known.download": "Download (CSV)",
    "known.print": "Print or save as PDF",
    "known.agree.SAME": "Same class",
    "known.agree.SAME_SIDE": "Same meaning",
    "known.agree.DIFFERENT": "Different",
    "known.agree.OPPOSITE": "Opposite",
    "known.status.FOUND": "Found",
    "known.status.FOUND_NOT_A_CANDIDATE": "In the file, but not chosen for review",
    "known.status.NOT_FOUND": "Not found",
    "known.status.SEVERAL_FOUND": "Several fit; give the position",
    "known.status.CASE_NOT_FOUND": "This case does not exist",
    "known.status.NOT_ANALYZED": "No finished analysis",
    "known.status.CLASS_NOT_UNDERSTOOD": "Class not understood",
    "known.status.VARIANT_NOT_UNDERSTOOD": "Variant not understood",
    "known.status.NEGATIVE": "Disease-causing variants found",
    "review.twoCopies": "People with two copies",
    "review.suggestTitle": "What your data say",
    "review.suggestHelp": "SIRALOOM read this from your data. It does not count until you accept it at the criterion below.",
    "review.suggestNoStrength": "You decide",
    "review.suggestCheck": "Check first",
    "review.suggestUse": "Fill in at {c}",
    "review.suggestFilled": "Filled in below. Read it and press Accept at {c}.",
    "license.trial": "Free trial, not for patients:",
    "get.custom": "Custom plan: your own accounts, analyses and months",
    "get.wish": "What do you need?",
    "get.wishExample": "for example 3 accounts, 20 analyses a month, 4 months",
    "terms.title": "License agreement",
    "terms.acceptLaboratory": "I have read the license agreement and the privacy policy. I may accept them for my laboratory, and I accept them.",
    "terms.accept": "I have read the license agreement and the privacy policy, and I accept them.",
    "terms.openPage": "Open the agreement on its own page",
    "terms.privacy": "Privacy policy",
    "get.title": "Get SIRALOOM",
    "get.lead": "Read and accept the agreement. Your email program then opens with a finished message. After we receive it, we send you the download link.",
    "get.plan": "Plan",
    "get.trial": "Free trial: 7 days, 10 analyses",
    "get.send": "Accept and send the request",
    "get.copy": "If no email window opened, copy this text into an email to",
    "license.usage": "Your license",
    "license.users": "Staff accounts: {used} of {limit}",
    "license.analyses": "Analyses: {used} of {limit}, until {date}",
    "audit.downloadList": "Download this history (Excel, CSV)",
    "audit.downloadAll": "Everything of the case with provenance (ZIP)",
    "audit.csvTime": "Time (UTC)",
    "audit.csvWhat": "What",
    "audit.csvWho": "Who",
    "audit.csvReason": "Reason",
    "audit.csvBefore": "Before",
    "audit.csvAfter": "After",
    "audit.csvVersion": "Program version",
    "workspace.findInPubmed": "Find in PubMed (opens a new tab)",
    "review.onlyReviewer": "Only a geneticist, reviewer or laboratory director records this.",
    "caseTabs.someone": "Another person",
    "caseTabs.otherChanged": "changed this case while the page was open",
    "caseTabs.otherChangedHelp": "Save your own text first, then show the new state.",
    "caseTabs.showNow": "Show the new state",
    "role.readOnly": "You can read this. Your role cannot change it: ask a laboratory director, geneticist, bioinformatician or scientist.",
    "role.eraseOnly": "Only the laboratory director or an administrator can erase a case and see this list.",
    "panels.badFile": "This file cannot be read. Choose the JSON file that you saved from PanelApp.",
    "storage.oldReading": "The space cannot be measured right now. These are the last numbers that were read.",
    "storage.usedShare": "used",
    "storage.freeOf": "free of",
    "storage.almostFull": "This disk is almost full. Free some space or add a larger disk.",
    "storage.sameDisk": "These folders are on one disk and share its space.",
    "storage.yourFiles": "Patient files and results kept by SIRALOOM",
    "storage.measured": "Measured on your server at",
    "storage.renewed": "The numbers renew by themselves every 10 seconds.",
    "settings.fileNotRead": "This file is not the list named here, so nothing was changed. Choose the file described beside the button.",
    "review.needsGenotypes": "First record the genotype of at least one family member above.",
    "review.saveText": "Save the text",
    "review.saveTextHelp": "Keeps the condition, interpretation and recommendation with this variant. A colleague who approves the class finds them here.",
    "review.textSaved": "Text saved. It is printed after the class is approved.",
    "quality.coverageFormat": "This file cannot be read (line {n}). Each line needs a gene, the share of its bases with enough reads in percent (0 to 100), and optionally the mean depth, separated by tabs or commas. Nothing was recorded.",
    "dataSources.nothingNewerSoFar": "Nothing newer was found, but at least one publisher did not answer. Try again later.",
    "dataSources.ownPopulation": "Own population frequencies",
    "dataSources.noVersion": "version not stated in the file",
    "dataSources.stopUsing": "Stop using",
    "dataSources.stopHelp": "new analyses will no longer use it. Earlier results and reports stay. Reason (at least 10 characters, for example: license ended):",
    "review.calculatedUsed": "Strength and reason were filled in at this criterion below. Check the linked evidence and press Accept.",
    "dataSources.note.DAILY": "This list is written new every day. SIRALOOM reminds you once a month; press Install a new release to take it earlier.",
    "dataSources.newestInUse": "The publisher's newest release is in use or on this server:",
    "dataSources.newestIs": "The publisher's newest release is",
    "dataSources.note.FIXED": "This genome sequence is fixed and gets no new releases.",
    "dataSources.note.RULES_PAGE": "New rule sets are looked for and approved on the page:",
    "dataSources.note.OWN_FILE": "Your laboratory makes this file. Copy a newer one to the folder and install it.",
    "dataSources.note.LICENSED_PUBLISHER": "Only license holders can see and download new releases. Sign in at the publisher, copy the file to the folder and install it.",
    "dataSources.note.SAME_FREQUENCIES": "Its population frequencies are the same as in 4.1, so nothing has to be installed.",
    "dataSources.note.NEEDS_SIRALOOM_UPDATE": "It can be installed after an update of SIRALOOM that can read it. Until then the release in use stays valid.",
    "dataSources.use.lab_population": "How often a variant is seen in people of your own region or laboratory. Shown beside gnomAD.",
    "dataSources.ownFile": "File made by your laboratory:",
    "dataSources.scoresTitle": "Prediction scores",
    "dataSources.scoresHelp": "Programs that estimate whether a variant harms the protein or the splicing. They are read together with VEP. Copy the files to the folder above, tick the score and enter the license where one is needed.",
    "dataSources.score.AlphaMissense": "Harm of a changed amino acid.",
    "dataSources.score.REVEL": "Harm of a changed amino acid. Free for non-commercial use; a commercial laboratory needs permission.",
    "dataSources.score.SpliceAI": "Change of splicing. Commercial use needs a license of Illumina.",
    "dataSources.score.CADD": "General harm of any variant. Commercial use needs a license of the University of Washington.",
    "dataSources.useScore": "Use",
    "dataSources.problem.NOT_FOUND": "No file in the folder yet. Files needed:",
    "dataSources.scoreDownload": "No file in the folder yet. SIRALOOM downloads it from the publisher (0.6 GB) when you tick it.",
    "dataSources.publisherPage": "page of the publisher",
    "dataSources.scoresNeedVep": "Install Ensembl VEP first.",
    "dataSources.scoresRunning": "VEP is being installed or waits for approval. Scores can be changed afterwards.",
    "dataSources.scoresApply": "Check and prepare these scores",
    "dataSources.scoresApplyHelp": "VEP is set up again with exactly the ticked scores and tested with known variants. The laboratory director then approves it. Finished cases are listed under Reanalysis.",
    "license.endsSoon": "The SIRALOOM license ends on {date}. After that day new analyses and reanalyses cannot start until the new license file is installed. Everything else stays open.",
    "license.ended": "The SIRALOOM license ended on {date}. New analyses and reanalyses cannot start until the new license file is installed. Cases, reviews and reports stay open.",
    "review.asideAlone": "ClinVar lists this variant as disease causing. It can be closed only alone, with a written reason of at least 10 characters, for example: one copy of a recessive gene, a carrier.",
    "reanalysis.included": "Included in analysis {n}, which is not finished yet",
    "review.pointsDiffer": "The class of this variant is {c}: it follows the ACMG/AMP 2015 combination rules. The points are a second view.",
    "workspace.stepProgress": "{n}% of the variants done",
    "review.linkEvidenceCount": "{n} of {m} linked",
    "review.knownInClinvar": "ClinVar: (likely) pathogenic",
    "settings.programVersion": "Program version",
    "review.asideListNewest": "The newest {n} are shown.",
    "review.asideNoDisease": "Tick those in genes without a known disease",
    "review.asideNoDiseaseHelp": "HPO links no disease to these genes. They are only ticked; close them with your reason.",
    "cases.noneWhy": "You see the cases you are assigned to. The laboratory director assigns people in the case, or opens all cases to the staff: Workspace Settings, Access and approval.",
    "generalRules.score": "Prediction score for PP3 and BP4 (one for all genes)",
    "generalRules.scoreInstalled": "installed",
    "generalRules.scoreMissing": "not installed: PP3 and BP4 would stay with the reviewer",
    "dataSources.askPublishers": "Look for new releases",
    "dataSources.asking": "Asking the publishers…",
    "dataSources.nothingNewer": "The publishers offer nothing newer than what you use.",
    "dataSources.publishersNotReached": "The server cannot reach the publishers. Without internet, copy new files to the references folder.",
    "dataSources.publisherNotReached": "This publisher did not answer. Try again later.",
    "dataSources.newerOffered": "New release available:",
    "dataSources.downloadNow": "Download from the publisher now: release",
    "dataSources.step.DOWNLOADING_RELEASE": "Downloading the release from the publisher…",
    "website.signInTitle": "Sign in at your laboratory",
    "website.signInBody": "SIRALOOM runs on your laboratory's own server. Open the address that your IT department gave you. If your laboratory does not have SIRALOOM yet, ask us for a trial.",
    "website.askTrial": "Ask for a trial",
    "review.ofRelative": "relative",
    "findings.none": "No clinical findings are recorded for this patient",
    "findings.waiting": "Findings in the order that wait to be accepted",
    "findings.why": "You can start, but SIRALOOM then cannot put the genes that fit the patient first.",
    "findings.open": "Record the findings",
    "workspace.fileToAccept": "A lab director must first accept the file, see above",
    "workspace.addFirstFile": "Add the patient's file to this case",
    "assays.otherwise": "otherwise",
    "license.licensedTo": "Licensed to",
    "license.testCopy": "Test copy, not for patients",
    "license.none": "No valid license: new analyses cannot start",
    "review.classNeedsPerson": "The accepted criteria do not give one class. Choose the class yourself and give the reason; then it can be approved.",
    "workspace.fileBeingMade": "The file with all variants is being made and is saved when it is complete. An exome takes about a minute, a genome an hour or longer. Keep this page open.",
    "workspace.openReviewSteps": "Open the review of this variant",
    "workspace.allCriteria": "All 28 criteria in one list",
    "triage.showMore": "Show 50 more",
    "common.serverNotReached": "The SIRALOOM server could not be reached. Check your network connection, then try again.",
    "storage.title": "Free space on your server",
    "storage.noQuota": "This is your laboratory's own storage. SIRALOOM sets no quota on it.",
    "storage.checkOn": "Before each upload and each analysis it only checks that enough space is free, so that the disk does not fill up in the middle of the work.",
    "storage.checkOff": "The check of the free space before an upload or analysis is switched off.",
    "review.steps": "Steps of the review",
    "review.step.patient": "Patient and family",
    "review.step.evidence": "Evidence",
    "review.step.criteria": "Criteria and class",
    "review.step.decision": "Decision",
    "review.step.all": "Everything on one page",
    "review.stepBack": "Back",
    "review.stepNext": "Next:",
    "review.filterList": "Filter the list",
    "dataSources.installAll": "Install all files found",
    "dataSources.installAllHelp": "Files found and ready to install:",
    "dataSources.approveAll": "Approve all and use",
    "dataSources.approveAllHelp": "Checked and waiting for the laboratory director. Read the results of each check below, then approve them together:",
    "dataSources.lookAtFirst": "These need a separate decision, because the check left a question:",
    "settings.set": "Set by your laboratory",
    "settings.default": "Standard value",
    "settings.tab.people": "People",
    "settings.tab.interpretation": "Interpretation",
    "settings.tab.files": "Files and reads",
    "settings.tab.security": "Access and approval",
    "settings.tab.reports": "Report",
    "settings.tab.connections": "Email and LIMS",
    "settings.tab.about": "About this installation",
    "common.comma": ",",
    "workspace.fromFile": "as in the file",
    "workspace.fileMadeWith": "Genome version of the file",
    "integration.directorApproves": "The laboratory director approves this part.",
    "review.asideChooseYourself": "{n} of them probably destroy the protein (stop, frameshift, splice site) or share a gene with a copy-number change. They are not closed together: look at each and tick it.",
    "caseTabs.stillRunning": "The analysis is still running. What is shown here is not complete: frequencies, ClinVar classes and variants can be missing. Do not decide yet.",
    "caseTabs.notFinished": "This analysis did not finish. What is shown here is not complete.",
    "caseTabs.nowFinished": "The analysis has finished.",
    "caseTabs.showResults": "Show the complete results",
    "casePanels.title": "Gene panels for this case (optional)",
    "casePanels.help": "With a panel, only its genes are interpreted. Without one, all genes are.",
    "casePanels.none": "No panels yet. Add them on the page Gene panels.",
    "cases.specimenSaved": "Specimen registered.",
    "cases.patientSpecimen": "Specimen of the patient",
    "cases.patientSpecimenHelp": "The person the report is about. Relatives in the same file are linked on the Family tab.",
    "policies.directorOnly": "Only the laboratory director can change the following settings.",
    "generalRules.title": "General rules",
    "generalRules.lead": "These rules are used for every gene that has no ClinGen expert-panel rules of its own. SIRALOOM has read the numbers from the publications named beside them. Compare them with your SOP and approve them.",
    "generalRules.notApproved": "Not approved yet",
    "generalRules.rule": "Rule",
    "generalRules.inUse": "In use now",
    "generalRules.published": "Will be used after approval",
    "generalRules.source": "Source",
    "generalRules.atLeast": "with at least",
    "generalRules.alleles": "observed alleles",
    "generalRules.about.BA1": "Too common to cause a rare disease: benign",
    "generalRules.about.PM2": "Absent or very rare in the population",
    "generalRules.about.PP3": "Prediction score points to damage (missense)",
    "generalRules.about.BP4": "Prediction score points to no effect (missense)",
    "generalRules.pm2Frequency": "Highest frequency (%)",
    "generalRules.pm2Alleles": "Fewest observed alleles",
    "generalRules.pm2Own": "ClinGen gives no number here. The numbers shown are a common choice: replace them with those of your SOP.",
    "generalRules.others": "PS1, PM4 and PM5 work without a number. PVS1, PP2, BP1, BS2 and PM1 use the gene lists in Workspace Settings. BS1 has no general number: it stays with the reviewer unless you enter one below. Everything else is decided by the reviewer.",
    "generalRules.approve": "Approve the general rules",
    "generalRules.done": "The general rules are approved. New analyses use them.",
    "specs.allTitle": "All rule sets, and changing a single number",
    "specs.from": "From",
    "specs.to": "To",
    "specs.addInterval": "Add a range",
    "specs.yes": "Yes",
    "nav.manual": "User manual",
    "reads.open": "Open reads",
    "reads.title": "Raw reads",
    "reads.blocked": "The browser blocked the new window. Allow windows for this page.",
    "reads.igv": "Sent to IGV on this computer. IGV must be open, with this patient's BAM or CRAM file loaded.",
    "reads.failed": "The reads could not be opened.",
    "policies.readViewer": "Opening the raw reads",
    "policies.readViewerDefault": "Default: IGV Desktop on the user's own computer.",
    "policies.readViewerHelp": "Give the address of your own viewer, or of IGV with the patient's file. SIRALOOM fills in these fields:",
    "policies.readViewerAddress": "Address (empty: IGV Desktop)",
    "policies.approveReadViewer": "Approve viewer",
    "cases.movedTitle": "Moved from GRCh37 to GRCh38",
    "cases.movedExplain": "This file was made with the older genome version. SIRALOOM moved it to GRCh38, because all rules and databases use GRCh38. The original file is kept.",
    "cases.movedCount": "Moved",
    "cases.movedReference": "Same as GRCh38, so no longer a variant",
    "cases.movedAside": "Not moved, not interpreted",
    "cases.movedUnseen": "For important genes ask for a GRCh38 file when you can: a few places can only be seen there.",
    "cases.movedOriginal": "Download the original file",
    "cases.movedAsideFile": "Download the variants that were not moved",
    "cases.build37Help": "GRCh37 files are moved to GRCh38 automatically. This takes a few minutes for a genome.",
    "account.email": "Email messages",
    "account.emailHelp": "SIRALOOM can write to you when an analysis is ready or stopped, a report waits for a signature or something needs attention. Emails never contain patient data: only how many messages wait, and a link.",
    "account.emailNotSetUp": "Your laboratory has not set up email yet. Messages are shown in SIRALOOM only.",
    "account.emailWanted": "Write to me by email",
    "account.emailOn": "You will get emails.",
    "account.emailOff": "You will not get emails any more.",
    "settings.emailTitle": "Email messages",
    "settings.emailState": "Email is set up. Send a test to your own address.",
    "settings.emailMissing": "Email is not set up. Your IT team fills in SMTP_HOST and MAIL_FROM in the settings file of the installation.",
    "settings.emailTest": "Send me a test message",
    "settings.emailSent": "The mail server accepted the test message for",
    "nav.erasures": "Erase patient data",
    "erase.kicker": "Privacy",
    "erase.title": "Erase patient data",
    "erase.intro": "A patient may ask that their data is removed. This page removes one case completely: samples, files, analyses, decisions, reports and messages. It cannot be undone.",
    "erase.law": "Before you erase: in many countries a laboratory must keep signed reports for several years, also when a patient asks for removal. Ask the person responsible for data protection in your laboratory.",
    "erase.elsewhere": "SIRALOOM cannot remove copies outside it: your backups, the original sequencing files, the LIMS, and reports already sent. Remove those too.",
    "erase.noCase": "Open the case first, then come back to this page.",
    "erase.case": "Case to erase",
    "erase.analyses": "Analyses",
    "erase.files": "Files",
    "erase.signed": "Signed reports",
    "erase.working": "An analysis of this case is still working. Cancel it first.",
    "erase.type": "Type the case identifier to confirm",
    "erase.why": "Why is it erased?",
    "erase.choose": "Choose…",
    "erase.passwordHelp": "Enter your password again to confirm that it is you.",
    "erase.button": "Erase this case for ever",
    "erase.started": "Erasing has started. The list below shows when it is finished.",
    "erase.list": "Proof of erased cases",
    "erase.listHelp": "The list says nothing about the patient. To check one case, type its identifier.",
    "erase.check": "Was this case erased? (identifier)",
    "erase.find": "Check",
    "erase.none": "No erased case found.",
    "erase.when": "Date",
    "erase.who": "By",
    "erase.state": "State",
    "erase.removed": "Removed",
    "erase.rows": "records",
    "erase.filesWord": "files",
    "erase.entries": "audit entries emptied",
    "erase.failed": "This did not work. Try again.",
    "signing.password": "Your password",
    "signing.passwordHelp": "Enter your password again: it is your signature under this report.",
    "account.kicker": "Personal",
    "account.title": "My account",
    "account.failed": "This did not work. Try again.",
    "account.passwordsDiffer": "The two new passwords are not the same.",
    "account.passwordChanged": "Password changed. Other devices are signed out.",
    "account.secondOn": "The second step is on. Keep the recovery codes in a safe place.",
    "account.secondOffDone": "The second step is off.",
    "account.secondRequired": "Your laboratory asks for a second sign-in step. Set it up here; the other pages open after that.",
    "account.external": "You sign in with your laboratory's own login system. Password and second step are managed there.",
    "account.password": "Change password",
    "account.current": "Current password",
    "account.new": "New password",
    "account.again": "New password again",
    "account.change": "Change password",
    "account.second": "Second sign-in step",
    "account.secondHelp": "After your password, SIRALOOM asks for six digits from an authenticator app on your phone (for example Google Authenticator, Microsoft Authenticator or Aegis). A stolen password alone is then not enough. No internet is needed.",
    "account.isOn": "On",
    "account.isOff": "Off",
    "account.codesLeft": "Recovery codes left",
    "account.recovery": "Your recovery codes",
    "account.recoveryHelp": "Each code works once instead of the phone. They are shown only now: print or store them safely.",
    "account.setUp": "Set up the second step",
    "account.scan": "Scan this picture with the authenticator app.",
    "account.enter": "Enter the six digits that the app shows.",
    "account.qr": "QR code for the authenticator app",
    "account.byHand": "Cannot scan? Type this key into the app:",
    "account.code": "Code from the authenticator app",
    "account.codeOrRecovery": "Or one of your recovery codes, if you do not have the phone.",
    "account.switchOn": "Switch on",
    "account.switchOff": "Switch off",
    "policies.signIn": "Signing in and signing reports",
    "policies.signInDefault": "Default: the password is asked again when a report is signed; the second sign-in step is each person's choice.",
    "policies.passwordAtSigning": "Ask for the password again when a report is signed",
    "policies.secondRequired": "Everybody needs a second sign-in step (authenticator app)",
    "policies.approveSignIn": "Approve sign-in rules",
    "quality.identical": "Identical on both copies",
    "policies.scopeUtr": "Clinical candidates and untranslated regions (5' and 3' UTR)",
    "policies.readLimits": "Limits for weak calls",
    "policies.readLimitsDefault": "No laboratory limits: gnomAD's published limits are used. A call below a limit gets a warning; it is never removed.",
    "limits.title": "Limits that decide a result",
    "limits.intro": "Every number in SIRALOOM that decides something about a patient, in one place. Each one says who chose it: a published standard, or your laboratory.",
    "limits.defaultIsNotAValidation": "A default is not a validation. Until your laboratory establishes a limit on its own samples, the program says that the number is only its default.",
    "limits.whatItDecides": "What it decides",
    "limits.value": "Value",
    "limits.whoChoseIt": "Who chose it",
    "limits.validation": "The validation behind it",
    "limits.fixedByStandard": "Fixed by a published standard",
    "limits.setByLaboratory": "Set by this laboratory",
    "limits.programDefault": "The program's default, not a validation",
    "limits.setElsewhere": "Set with this lane's own settings:",
    "limits.notHere": "Not set here",
    "limits.defaultWas": "The program's default:",
    "limits.approve": "Approve {count} changed limit(s)",
    "limits.saved": "The limits are saved. New analyses use them.",
    "limits.saveFailed": "The limits were not saved",
    "limits.loadFailed": "The limits could not be read",
    "limits.groupCnv": "Copy numbers",
    "limits.groupMito": "Mitochondrial variants",
    "limits.groupChromosome": "Chromosome numbers",
    "limits.groupIdentity": "Sample identity and contamination",
    "limits.groupGeneCopies": "Duplicated genes",
    "limits.groupRepeats": "Repeat expansions",
    "limits.groupRearrangement": "Rearrangements",
    "limits.groupSnv": "Small variants",
    "limits.groupOther": "Other",
    "settings.tab.limits": "Limits",
    "validation.title": "Validation studies",
    "validation.intro": "The evidence behind each analysis: what was measured, against which reference material, with which versions and limits, and what came out. A draft may be changed; an approved study never is, so a report can always show its validation as it stood when it was signed.",
    "validation.softwareDoesNotDecide": "SIRALOOM states what the evidence supports. Whether an analysis is used on patients, and for what, is the laboratory director's decision.",
    "validation.none": "No validation study has been written yet.",
    "validation.study": "Study",
    "validation.studyTitle": "Title of the study",
    "validation.status": "Status",
    "validation.statusDRAFT": "Draft",
    "validation.statusAPPROVED": "Approved",
    "validation.statusWITHDRAWN": "Withdrawn",
    "validation.whatItConcluded": "What it concluded",
    "validation.document": "Document",
    "validation.openReport": "Open the report",
    "validation.approveThis": "Approve this study",
    "validation.sign": "Sign the approval",
    "validation.withdraw": "Withdraw",
    "validation.approved": "The study is approved. It is now fixed and can be named as the validation of this analysis.",
    "validation.withdrawn": "The study is withdrawn. It stays readable, and no setting may name it.",
    "validation.written": "The draft is saved. The laboratory director approves it before it counts as a validation.",
    "validation.writeNew": "Write a new study",
    "validation.saveDraft": "Save the draft",
    "validation.draftIsNotApproved": "A draft is not a validation. It becomes one when the laboratory director signs it.",
    "validation.replacesAnother": "Replaces an earlier study",
    "validation.analysis": "Analysis validated",
    "validation.author": "Written by",
    "validation.siraloomVersion": "SIRALOOM version",
    "validation.caller": "Variant caller and version",
    "validation.build": "Reference genome",
    "validation.intendedUse": "What this analysis is used for: the specimen, the patients, the question",
    "validation.notValidatedFor": "Not validated for (one per line)",
    "validation.comparison": "How the comparison was made",
    "validation.materials": "Reference material",
    "validation.material": "Material",
    "validation.version": "Version",
    "validation.source": "Source",
    "validation.regions": "Regions",
    "validation.samples": "Samples",
    "validation.note": "Note",
    "validation.agreements": "What came out, per variant type",
    "validation.variantType": "Variant type",
    "validation.expected": "In the material",
    "validation.found": "Found",
    "validation.wrongGenotype": "Wrong genotype",
    "validation.extra": "Extra",
    "validation.repeats": "Repeat measurements",
    "validation.repeatKind": "Kind",
    "validation.compared": "Compared",
    "validation.same": "Identical",
    "validation.detection": "Dilution or mixture series",
    "validation.level": "Level (a share, e.g. 0.05)",
    "validation.replicates": "Replicates",
    "validation.detected": "Detected",
    "validation.deviations": "What was not tested, or went differently (one per line)",
    "validation.confirmationPolicy": "How a reported result is confirmed",
    "validation.addRow": "Add a row",
    "validation.removeRow": "Remove",
    "validation.loadFailed": "The validation studies could not be loaded.",
    "validation.saveFailed": "That could not be saved.",
    "validation.reportFailed": "The report could not be opened.",
    "validation.laneSnv": "SNV and indel interpretation",
    "validation.laneCnv": "Copy-number interpretation",
    "validation.laneMito": "Mitochondrial interpretation",
    "validation.laneGeneCopies": "Duplicated gene interpretation",
    "validation.laneRepeats": "Repeat expansion interpretation",
    "validation.laneRearrangements": "Rearrangement interpretation",
    "validation.laneChromosomes": "Chromosome number interpretation",
    "validation.laneMedicines": "Medicines and HLA interpretation",
    "validation.laneOther": "Other analysis",
    "settings.tab.validation": "Validation",
    "policies.readDepth": "Minimum reads",
    "policies.readDepthOne": "Minimum reads on a single copy (male X and Y)",
    "policies.readQuality": "Minimum genotype quality (GQ)",
    "policies.readFraction": "Minimum share of reads for a heterozygous call (0 to 0.5)",
    "policies.approveReadLimits": "Approve limits",
    "review.reads": "Reads (patient)",
    "review.readsOf": "reads with the variant",
    "policies.lofClinGen": "ClinGen publishes this list free of charge:",
    "policies.lofClinGenHelp": "Loads the genes with sufficient evidence that losing one copy causes disease (score 3). Check the list, then approve it.",
    "policies.lofRecessive": "Also load the genes of recessive diseases (score 30). ClinGen gives this score for the inheritance, not for loss of function: check them.",
    "policies.lofNone": "No gene with this score was found in the file.",
    "integration.onlyProblems": "Only messages with a problem",
    "integration.noProblems": "No message with a problem.",
    "order.cancelled": "Order canceled",
    "order.cancelledOn": "The hospital canceled this order on",
    "order.cancelReason": "Reason given:",
    "order.cancelledHelp": "No analysis of this case is started and no report is signed. An analysis that is already running is not stopped; you can cancel it on the Analysis page.",
    "order.continue": "Continue the case",
    "order.continueAsk": "Why does the laboratory continue although the order was canceled? The reason is kept in the audit log.",
    "integration.connection": "Connection of this installation",
    "integration.line": "Direct line for HL7 v2 orders (MLLP)",
    "integration.lineOff": "Switched off. To use it, the administrator sets LIMS_MLLP_PORT, LIMS_MLLP_KEY and LIMS_MLLP_ALLOWED_SOURCES in the settings file of the server.",
    "integration.lineAnswers": "Working, port",
    "integration.lineSilent": "Switched on but not answering, port",
    "integration.lineKeyInvalid": "Its integration key is missing or revoked: orders are refused.",
    "integration.lineFrom": "Accepts orders from",
    "integration.lineEncrypted": "encrypted (TLS)",
    "integration.linePlain": "not encrypted: use it only inside the laboratory network",
    "integration.resultHosts": "Signed results may be sent to",
    "integration.resultHostsNone": "No computer yet (INTEGRATION_RESULT_ALLOWED_HOSTS is empty)",
    "workspace.preparingStep": "Being prepared: the variants are registered",
    "workspace.reanalysisEarlier": "Earlier notices of this case",
    "workspace.reanalysisCoversAll": "One reanalysis uses all present data. It answers these notices too.",
    "integration.changeCodes": "Change the present list",
    "integration.removeCode": "Remove",
    "dataSources.replaced": "Replaced versions still on the disk",
    "dataSources.replacedHelp": "SIRALOOM keeps its own copy of every version. A replaced version can be removed to free disk space. Your original file and all earlier results stay. To use the version again, install it again.",
    "dataSources.replacedInUse": "An unfinished analysis of the last 30 days used this version.",
    "dataSources.removeFiles": "Remove files",
    "dataSources.removeReason": "Reason (at least 10 characters)",
    "dataSources.removeConfirm": "Remove these files",
    "dataSources.freed": "Disk space freed:",
    "reanalysis.search": "Find a case",
    "reanalysis.searchButton": "Search",
    "reanalysis.waitingCount": "waiting for a decision",
    "reanalysis.shownCount": "shown",
    "reanalysis.more": "Show more",
    "review.familyPending": "The relatives' results are still being read. Wait for them before you decide: inheritance is not known yet.",
    "triage.familyPending": "The relatives' results are still being read. This list does not know yet which variants are inherited or new. It is updated by itself when they are ready.",
    "triage.familyFailed": "The relatives' results could not be read. This list does not use the family.",
    "triage.openFamily": "Open the Family page",
    "review.followupDone": "Mark as done",
    "review.followupCancel": "Cancel plan",
    "review.followupChanged": "The follow-up plan was updated.",
    "triage.parentsDoNotFit": "The patient's genotypes do not fit the recorded parents. A sample may be swapped, or a person in the family tree is not the biological parent. Do not use \"de novo\" or \"one variant from each parent\" until this is solved.",
    "candidates.part.known": "known variant",
    "facts.classification": "Classification",
    "facts.reviewStatus": "Review status",
    "facts.condition": "Condition",
    "facts.submitter": "Submitted by",
    "facts.hgmdClass": "HGMD class",
    "facts.rankscore": "Rank score",
    "facts.accession": "Accession",
    "facts.disease": "Disease",
    "facts.inheritance": "Inheritance",
    "facts.validity": "Gene-disease validity",
    "facts.diseaseId": "Disease number",
    "facts.panel": "Expert panel",
    "facts.matches": "Findings of the patient that belong to this disease",
    "facts.noMatches": "None of the recorded findings is listed for this disease.",
    "sourceUse.title": "What each source gave",
    "sourceUse.help": "How many questions about the candidate variants and their genes each source received, and how many it could answer.",
    "sourceUse.source": "Source",
    "sourceUse.asked": "Asked",
    "sourceUse.answered": "Answered",
    "sourceUse.USED": "Used",
    "sourceUse.NOT_ASKED": "Not asked",
    "sourceUse.NO_ANSWER": "No answer",
    "sourceUse.FAILED": "Failed",
    "review.databases": "CLINVAR / HGMD",
    "review.databasesNone": "This variant is not in ClinVar or in another installed variant database.",
    "review.singleSubmissions": "Single submissions",
    "review.gateNotAssessed": "Not assessed yet",
    "common.fingerprint": "File fingerprint (proves that the file did not change)",
    "review.secondaryPolicyNeeded": "Enter the name and version of your laboratory's policy for secondary findings to save the decision.",
    "policies.ranking": "Gene ranking by the patient's findings (Exomiser)",
    "policies.rankingHelp": "Which knowledge Exomiser compares with the patient. All species: fewer disease genes fell outside the first 10 in our 100 test patients. Human data only: more disease genes in first place, and the better result in a published study of 386 patients. Validate the choice with your own solved cases.",
    "policies.rankingDefault": "All species (default).",
    "policies.rankingMode": "Knowledge used",
    "policies.rankingAll": "All species: human, mouse, fish",
    "policies.rankingHuman": "Human data only",
    "policies.approveRanking": "Approve gene ranking",
    "operations.otherRoles": "This page is for the laboratory director, the administrator, the bioinformatician and the laboratory scientist.",
    "resources.checkFirst": "Run the qualification first: this release has no successful check with this version number.",
    "review.fStatus": "Status",
    "review.fMethod": "Method",
    "review.fResult": "Result",
    "review.fLaboratory": "Laboratory",
    "review.fAccession": "Accession number",
    "review.fAction": "Action",
    "review.fDue": "Due date",
    "review.fPolicy": "Laboratory policy",
    "review.fPolicyVersion": "Policy version",
    "review.fConsent": "Patient consent",
    "review.fDisposition": "Decision",
    "review.fStrength": "Criterion strength",
    "reports.decisionCount": "Decisions",
    "reports.reportableCount": "To be reported",
    "review.unconfirmed": "Filled in but not confirmed, so not counted for the class:",
    "review.unconfirmedAsk": "Approve the class without them?",
    "pedigree.genotypesMerged": "The family files were only put together (merged), not called together. Where a relative has no record, nobody looked at that position: SIRALOOM shows it as not tested, never as “does not carry it”. For de novo and segregation, ask for a jointly called file.",
    "pedigree.genotypesNotExamined": "Relatives’ positions not examined",
    "quality.recordsSplit": "Some records hold more than one change; each change is one variant, so there are more variants than records.",
    "phenotypeIntake.orderSection": "From the test order",
    "phenotypeIntake.orderHelp": "Received with the order from your LIMS. Accept a finding to record it; only recorded findings are used in the analysis.",
    "phenotypeIntake.orderDiagnoses": "Diagnoses in the order",
    "cases.specimenUnnamed": "Specimen of the order (no identifier)",
    "cases.completeOrdered": "The order from your LIMS registered this specimen. Enter its identifier and the sample name used in the VCF file.",
    "cases.completeSpecimen": "Save specimen",
    "review.openLofList": "Open the gene list",
    "quality.checkGate": "Check the gate",
    "workspace.signElsewhere": "This report is a draft. It is read and signed on the Reportability tab.",
    "workspace.openReportability": "Open the Reportability tab",
    "caseTabs.onlyPanel": "This analysis interprets only the genes of",
    "caseTabs.onlyPanelHelp": "Variants in other genes are in the Variants tab, marked as outside the panel.",
    "caseTabs.changed.GENE_PANEL": "the gene panel",
    "policies.basis": "Basis (your curation)",
    "policies.criteriaForGene": "Criteria that may be proposed for this gene",
    "policies.code.PP2": "missense changes are a common cause and rarely benign",
    "policies.code.BP1": "mainly truncating changes cause the disease",
    "policies.code.BS2": "seen in healthy adults although the disease starts early",
    "policies.code.PM1": "the change lies in a critical region of the protein",
    "policies.pp2bp1": "PP2 and BP1 contradict each other.",
    "policies.bs2Inheritance": "Inheritance for BS2",
    "policies.bs2AR": "Recessive: count homozygotes",
    "policies.bs2AD": "Dominant: count heterozygotes",
    "policies.bs2Minimum": "Healthy carriers needed",
    "policies.pm1Regions": "Protein regions of the MANE Select transcript, one per line: start-end name",
    "policies.listWaiting": "New list, waits for approval below",
    "policies.listApproved": "Approved list",
    "policies.findGene": "Find a gene",
    "policies.findMore": "Type a gene name to find the others.",
    "panels.genesStored": "genes",
    "panels.renamed": "Old names replaced",
    "panels.removedFromCase": "Panel taken off the case. Analyses already made keep the panel they were made with.",
    "panels.currentCase": "Open case",
    "panels.greenOfAll": "Genes used / in the panel",
    "panels.ownPanel": "Own panel",
    "panels.removeFromCase": "Take off this case",
    "panels.showGenes": "Show genes",
    "panels.level3": "Used (green)",
    "panels.level2": "Not used: moderate evidence (amber)",
    "panels.level1": "Not used: low evidence (red)",
    "panels.level0": "Not used: not rated",
    "panels.keepUnknown": "I checked these names. Keep them as they are; they match only an annotation with exactly this name.",
    "reports.stillNeeded": "Still needed before this report",
    "review.asideBefore": "Closed in the earlier analysis",
    "review.asideEvidenceChanged": "the evidence has changed since then",
    "review.asideAsBefore": "Close again as in the earlier analysis",
    "review.asideAsBeforeHelp": "Only variants whose criteria and ClinVar class have not changed. Each keeps its earlier reason. If the patient's findings changed, look at them first.",
    "review.technicalDetails": "Technical details",
    "reports.comment": "Interpretation and recommendations for the report",
    "reports.commentHelp": "Printed in the report as you write it. Example: genetic counseling is recommended; reanalysis can be requested after one year.",
    "reports.messageSigned": "The report is signed. Open the PDF to send it.",
    "qcMetric.mean_genome_coverage": "Mean coverage of the genome (×)",
    "workspace.waitsForSignature": "Closes when the report is signed",
    "workspace.workingFiles": "Working files made by SIRALOOM",
    "phenotypeIntake.moreDetail": "More detail: onset, severity, body site, frequency (optional)",
    "phenotypeIntake.remove": "Remove",
    "phenotypeIntake.removeReason": "Why is this finding removed? The reason is kept in the audit trail.",
    "phenotypeIntake.removed": "Finding removed",
    "reports.negative": "No variant to report",
    "reports.negativeHelp": "No candidate variant needs a decision. Create the draft, read it, and sign it as a negative report.",
    "reports.signoutWaits": "Decide every variant above first; then this report can be signed.",
    "caseTabs.changed": "Recorded after this analysis read the case:",
    "caseTabs.changed.PHENOTYPES": "clinical findings",
    "caseTabs.changed.FAMILY": "family information",
    "caseTabs.changed.REFERRAL": "the referral",
    "caseTabs.changedHelp": "This analysis and its report do not use it.",
    "caseTabs.changedStart": "Start a new analysis to use it",
    "quality.sexNotKnown": "Not known",
    "quality.changeValues": "Change the values",
    "quality.enterValues": "Enter the values of this sample",
    "qcMetric.mean_target_coverage": "Mean coverage of the target (×)",
    "qcMetric.mean_coverage": "Mean coverage (×)",
    "qcMetric.contamination_pct": "Contamination (%)",
    "qcMetric.pct_duplicate_reads": "Duplicate reads (%)",
    "qcMetric.pct_target_bases": "Target bases read {n}× or more (%)",
    "qcMetric.pct_genome_bases": "Genome bases read {n}× or more (%)",
    "variants.noCandidates": "No candidate variant is left after the frequency and consequence rules. Choose All to see every variant.",
    "review.nothingToClassify": "No candidate variant, so no variant needs a class. The result is negative; prepare the report under Reportability.",
    "workspace.startHere": "Start the analysis",
    "workspace.fileToAnalyse": "File to analyze",
    "workspace.selectFile": "Select a file…",
    "workspace.noFileYet": "No checked file in this case yet",
    "workspace.addFile": "Add another file to this case",
    "policies.caseAccess": "Who may open a case",
    "policies.caseAccessDefault": "Only the people assigned to a case can open it (default).",
    "policies.caseAccessMode": "Case access",
    "policies.caseAccessAssigned": "Only people assigned to the case",
    "policies.caseAccessAll": "All laboratory members, each within their role",
    "policies.approveCaseAccess": "Approve case access",
    "caseAccess.openToMembers": "All laboratory members can open this case, each within their role. This is set by the laboratory:",
    "cases.noSampleInFile": "No sample name was found in this file. Check that it is a VCF with a patient's genotypes.",
    "cases.readSampleName": "Choose the VCF to read its sample name",
    "cases.readSampleHelp": "The name must be the same as in the file. Nothing is uploaded yet.",
    "cases.samplesInFile": "Samples in the file:",
    "cases.uploadPicked": "Upload {name}",
    "callerAcceptance.title": "This file waits for the laboratory director",
    "callerAcceptance.waiting": "The analysis can start after a laboratory director accepts this caller. The directors have been told; they open this case and decide here.",
    "callerAcceptance.explain": "The caller writes this field differently from the VCF standard. SIRALOOM keeps it as written and does not calculate with it. Accept it if your laboratory has validated this caller.",
    "callerAcceptance.sop": "SOP reference",
    "callerAcceptance.reason": "Reason (minimum 10 characters)",
    "callerAcceptance.all": "Accept for all files of this caller version, so it is not asked again",
    "callerAcceptance.accept": "Accept",
    "callerAcceptance.reject": "Do not accept this file",
    "fileCheck.caller": "Variant caller",
    "fileCheck.samples": "Samples in the file",
    "fileCheck.records": "Variants",
    "fileCheck.build": "Reference genome in the file",
    "fileCheck.format": "Format",
    "fileCheck.technical": "Technical details",
    "work.waitingDirector": "Waiting for the director to accept the caller",
    "expertPanels.completed": "{n} of them were read more completely and need approval again.",
    "cutoffs.manualList": "Rules that stay with the reviewer",
    "expertPanels.title": "Expert-panel rules",
    "expertPanels.lead": "ClinGen expert panels publish their own ACMG rules for some genes. Add them, approve them once, and every new analysis uses the rules of the panel for its genes. All other genes use the general rules above.",
    "expertPanels.imported": "Rule sets added",
    "expertPanels.genes": "Genes",
    "expertPanels.waiting": "Waiting for approval",
    "expertPanels.inUse": "Used by new analyses",
    "expertPanels.fromInternet": "Add from the ClinGen website",
    "expertPanels.fromCopy": "Add from the copy included with SIRALOOM ({n} rule sets, ClinGen data of {date})",
    "expertPanels.reading": "Reading the rules… about half a minute",
    "expertPanels.added": "{n} rule sets added, {old} were already here.",
    "expertPanels.notRead": "The website did not answer for",
    "expertPanels.reason": "Reason (minimum 10 characters)",
    "expertPanels.reference": "SOP reference",
    "expertPanels.approve": "Approve {n} rule sets",
    "expertPanels.approving": "Approving…",
    "expertPanels.approvedNow": "{n} rule sets approved. Next: approve their frequency cut-offs further down on this page.",
    "expertPanels.flagged": "{n} finished cases were added to the reanalysis inbox.",
    "expertPanels.working": "The approved rules are being put in use. This takes about a minute.",
    "expertPanels.notInUse": "Some approved rules are not used by analyses yet.",
    "expertPanels.openReference": "Open Reference data",
    "reanalysis.case": "Case",
    "reanalysis.analysis": "Analysis",
    "reanalysis.notNeeded": "Not needed",
    "reanalysis.notNeededReason": "Why this case does not need to be repeated",
    "reanalysis.confirmNotNeeded": "Record decision",
    "reanalysis.cancel": "Cancel",
    "reanalysis.declined": "Recorded: reanalysis not needed.",
    "resources.advanced": "All registered releases and manual registration",
    "resources.advancedHelp": "For special cases: other sources, details of every check, storage.",
    "dataSources.title": "Reference data",
    "dataSources.help": "Copy the publisher's file to the reference-data folder on your laboratory's own SIRALOOM computer, choose it here, and SIRALOOM checks and installs it. The laboratory director then approves it. Analyses use only approved releases.",
    "dataSources.folder": "Folder on the server: “references” in SIRALOOM's data directory. SIRALOOM sees it as",
    "dataSources.noFolder": "No folder for reference files is set on your laboratory's SIRALOOM computer. Your IT department sets RESOURCE_STAGING_LOCAL_SOURCE_ROOTS in the SIRALOOM settings file and restarts it.",
    "dataSources.truncated": "The folder holds too many files to look through completely. Move the reference files to the top of the folder.",
    "dataSources.loading": "Looking for reference files…",
    "dataSources.lookAgain": "Look for files again",
    "dataSources.need.REQUIRED": "Required",
    "dataSources.need.RECOMMENDED": "Recommended",
    "dataSources.need.OPTIONAL": "Optional",
    "dataSources.licence": "Needs a license",
    "dataSources.inUse": "In use",
    "dataSources.notInstalled": "Not installed",
    "dataSources.newRelease": "Install a new release",
    "dataSources.install": "Install",
    "dataSources.cancel": "Cancel",
    "dataSources.scoresRead": "Prediction scores read with it:",
    "dataSources.use.reference": "The genome sequence every variant is checked against.",
    "dataSources.use.vep": "Works out the gene, transcript and protein change of every variant.",
    "dataSources.use.gnomad": "How often a variant is seen in the general population.",
    "dataSources.use.clingen_rules": "The rule sets used to classify variants. Import and approve them on the ACMG specifications page first.",
    "dataSources.use.clinvar": "Classifications that other laboratories have published.",
    "dataSources.use.hpo": "The dictionary of clinical features, used to record what the patient has.",
    "dataSources.use.hpoa": "Which clinical features belong to which disease; used to match the patient to a disease.",
    "dataSources.use.clingen_validity": "How well the link between a gene and a disease is proven.",
    "dataSources.use.omim": "Genes and the diseases they cause, with inheritance.",
    "dataSources.use.hgmd": "Disease-causing variants reported in the literature.",
    "dataSources.use.exomiser": "Ranks variants by how well they match the patient's clinical features.",
    "dataSources.chooseFile": "Choose the file",
    "dataSources.noFile": "No suitable file was found in the folder above.",
    "dataSources.getFile": "File to download:",
    "dataSources.fromInternet": "Download it from NCBI now (about 1 GB; needs internet access)",
    "dataSources.ownRules": "The rule sets approved in this installation",
    "dataSources.release": "Release (not written in the file)",
    "dataSources.licenceReference": "License reference of your laboratory",
    "dataSources.licenceExample": "Contract number, date",
    "dataSources.scores": "Prediction scores to read with it",
    "dataSources.noScores": "No score files (REVEL, AlphaMissense, SpliceAI, CADD) were found in the folder.",
    "dataSources.problem.INDEX_MISSING": "The index file (.tbi) is missing.",
    "dataSources.problem.FILE_MISSING": "One of its two files is missing.",
    "dataSources.problem.CHECKSUM_FILE_MISSING": "md5checksums.txt is missing next to it.",
    "dataSources.problem.EXOMISER_PARTS_MISSING": "The data folders (…_hg38, …_phenotype) were not found.",
    "dataSources.step.CHECKING_FILES": "Reading the file…",
    "dataSources.step.UNPACKING": "Unpacking the annotation cache…",
    "dataSources.step.DOWNLOADING": "Downloading and preparing the reference genome…",
    "dataSources.step.BUILDING_REFERENCE": "Preparing the reference genome…",
    "dataSources.step.COPYING": "Copying the file…",
    "dataSources.step.CHECKING": "Checking the release with known answers…",
    "dataSources.startedAt": "Started at",
    "dataSources.mayLeave": "You can leave this page; large files take up to a few hours.",
    "dataSources.failed": "Not installed.",
    "dataSources.readyToApprove": "Checked and ready for approval:",
    "dataSources.installedBy": "Installed by",
    "dataSources.replaces": "It replaces",
    "dataSources.replacesHelp": "Finished cases that could be affected are listed under Reanalysis.",
    "dataSources.reason": "Reason for the decision",
    "dataSources.reasonExample": "Example: Release reviewed according to SOP-BI-004",
    "dataSources.approve": "Approve and use",
    "dataSources.refuse": "Refuse",
    "dataSources.directorApproves": "The laboratory director approves it on this page.",
    "workspace.reanalysisWhy": "Why is it analyzed again?",
    "workspace.reanalysisWhyPlaceholder": "New ClinVar release; new findings in the patient; request of the clinician",
    "quality.earlierHelp": "An earlier analysis of the same file has quality values from your laboratory. The measurement is the same, so you can copy them and only assess the gate again.",
    "quality.earlierCopy": "Copy the earlier values",
    "quality.earlierCopied": "Values copied. Now check the gate",
    "review.saved.ACCEPT": "accepted and saved",
    "review.saved.MODIFY": "changed and saved",
    "review.saved.REJECT": "rejected and saved",
    "review.earlierTitle": "Earlier decisions of your laboratory on this variant",
    "review.earlierCases": "Other cases that carry it",
    "review.earlierSameCase": "this patient",
    "review.earlierUse": "Use it as a starting point",
    "review.earlierUsed": "The disease, texts and criterion strengths are filled in below. Check each criterion and confirm it.",
    "review.earlierReason": "As decided earlier in case",
    "review.earlier": "Your laboratory signed it before as",
    "workspace.anotherFile": "Start an analysis with another file or profile",
    "settings.invitationRevoked": "Invitation withdrawn.",
    "settings.pendingInvitations": "Invitations waiting",
    "settings.validUntil": "Valid until",
    "policies.lofGene": "Add one gene",
    "policies.lofBasis": "Why loss of function causes disease",
    "policies.lofReference": "Source link",
    "policies.lofAdd": "Add gene to the list",
    "integration.testCode": "Test code in your LIMS",
    "integration.testProfile": "Analysis to run",
    "integration.addCode": "Add code",
    "cases.stage": "Where the case is",
    "cases.noPatientDetails": "No patient details recorded yet",
    "cases.vcfSample": "VCF sample",
    "workspace.noReportedFinding": "No variant is reported.",
    "cases.nextFollow": "Follow the analysis",
    "cases.nextProblem": "See what stopped it",
    "cases.nextReview": "Review the variants",
    "cases.nextSign": "Check and sign the report",
    "cases.nextReport": "Open the signed report",
    "cases.nextStart": "Start the analysis",
    "cases.nextIntake": "Complete the case",
    "reports.outdatedHelp": "A class changed after its reportability decision. Press “Evaluate reportability”, then decide again.",
    "reports.olderDraft": "Replaced by a newer draft",
    "review.reopen": "Open again to correct",
    "review.reopenHelp": "Before the report is signed. Write the reason first. The reportability decision and the draft report must be made again.",
    "review.reopened": "Opened again. Correct it, approve it, then decide reportability again and create a new draft.",
    "audit.automatic": "SIRALOOM (automatic)",
    "setup.stepsTitle": "Before your first patient",
    "setup.done": "Done",
    "setup.toDo": "To do",
    "setup.stillMissing": "Still missing:",
    "setup.step.identity": "Laboratory details for the report",
    "setup.stepHelp.identity": "Name, address, accreditation and director printed on every report. The laboratory director approves them.",
    "setup.step.people": "Invite your staff",
    "setup.stepHelp.people": "At least a laboratory director and a clinical geneticist.",
    "setup.step.data": "Reference data",
    "setup.stepHelp.data": "Reference genome, VEP, gnomAD and ClinVar are installed and approved.",
    "setup.step.rules": "Approve the ACMG rules",
    "setup.stepHelp.rules": "The rule set and cut-offs your laboratory classifies with.",
    "setup.step.assay": "Add your test and its quality limits",
    "setup.stepHelp.assay": "One profile per test: panel, exome or genome.",
    "setup.step.case": "Create the first case",
    "setup.stepHelp.case": "Start with a sample whose answer you already know.",
    "setup.step.report": "Sign the first report",
    "setup.stepHelp.report": "Review the variants, check the report and sign it out.",
    "waiting.review": "Waiting for variant review",
    "waiting.reviewHelp": "Cases whose analysis is finished and whose variants need a person's decision. Oldest first.",
    "waiting.reports": "Waiting for sign-out",
    "waiting.reportsHelp": "Cases with a draft report to check and sign. Oldest first.",
    "waiting.none": "Nothing is waiting.",
    "review.ownClass": "Choose a class yourself",
    "review.recordClass": "Record this class",
    "review.noEvidenceForClass": "This variant has no recorded evidence to base a class on.",
    "review.classRecorded": "Class recorded. Approve it below when you are ready.",
    "review.condition": "Condition the variant is reported for",
    "review.conditionPlaceholder": "e.g. Bohring-Opitz syndrome",
    "review.conditionId": "OMIM or MONDO number",
    "review.conditionInheritance": "Inheritance of the condition",
    "review.reportText": "Interpretation printed on the report",
    "review.reportTextPlaceholder": "What the variant does, how it fits this patient, and the conclusion. Without it the approval reason is printed.",
    "review.recommendation": "Recommendation printed on the report",
    "review.recommendationPlaceholder": "e.g. genetic counseling; test the parents",
    "review.conditionMissing": "Write the condition: a report of a pathogenic variant should name the disease.",
    "quality.checkAgain": "New quality values were recorded after the last check. Check the gate again with the button under \"Change the values\".",
    "quality.identityDone": "Sample identity checks finished. Check the QC gate again.",
    "quality.assayAttached": "QC profile attached.",
    "quality.numbersOnly": "Write numbers only.",
    "quality.chooseAssay": "Choose a QC profile",
    "quality.attachAssay": "Use this profile",
    "quality.createAssay": "Create an assay QC profile first",
    "quality.saveAndAssess": "Save values and check the gate",
    "quality.otherMetric": "Record another metric",
    "quality.noCoverageYet": "No coverage imported yet: gaps are not known",
    "assays.whoMayEdit": "Only the laboratory director or an administrator can add a profile.",
    "assays.startHelp": "These are common starting values. Replace them with the limits from your own validation.",
    "review.noCriterionYet": "No criterion met yet",
    "review.asideChoose": "Choose",
    "review.asideRefused": "This one points to disease or is being reviewed. It needs its own decision.",
    "review.asideTitle": "Considered, not reported",
    "review.asideHelp": "Every candidate needs a decision before the report. Give a class to the ones that may explain the patient. The others can be closed here with a reason; the report says how many were considered.",
    "review.asideReason": "Reason",
    "review.asideNote": "Note (needed to close all at once)",
    "review.asideChosen": "Close chosen",
    "review.asideAll": "Close all others",
    "review.asideAllNeedsReason": "Write a note first",
    "review.asideList": "Closed, not reported",
    "review.asideBack": "Bring back",
    "review.asideDone": "Closed as not reported.",
    "review.asideUndone": "The variant is open again.",
    "review.aside.PHENOTYPE_DOES_NOT_FIT": "Does not fit the patient's findings",
    "review.aside.INHERITANCE_DOES_NOT_FIT": "Does not fit the inheritance",
    "review.aside.NOT_ENOUGH_EVIDENCE": "Not enough evidence",
    "review.aside.LIKELY_NOT_DISEASE_CAUSING": "Unlikely to cause disease",
    "review.aside.TECHNICAL_ARTEFACT": "Technical artifact",
    "review.aside.OTHER": "Other",
    "review.dismiss": "Close message",
    "review.editFamily": "Change family members in the Family tab",
    "review.criteria.counting": "Counting now",
    "review.criteria.judgement": "Needs your judgment",
    "review.criteria.notMet": "Not met or not applicable",
    "review.none": "No review candidates",
    "review.refreshHelp": "No variant has a class yet. Choose one of the variants below to decide its criteria and class.",
    "review.select": "Select a variant",
    "review.dossier": "The clinical review dossier will appear here.",
    "review.clinicalClassification": "Clinical classification",
    "review.build": "Genome version",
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
    "review.phenotypeMatchUnvalidated": "Term overlap is review context only; not a diagnostic score.",
    "review.phenotypeMatchNoTerms": "No patient phenotype terms match the disease annotations.",
    "review.hpoaAssertions": "HPO disease-phenotype assertions",
    "review.hpoaDisease": "Disease identifier",
    "review.hpoaNot": "NOT reported",
    "review.hpoaReported": "Reported",
    "review.hpoaEvidence": "Evidence code",
    "review.hpoaFrequency": "Source frequency",
    "review.hpoaOnset": "Onset",
    "review.hpoaSex": "Sex context",
    "review.hpoaReviewOnly": "Source assertions for review; not a diagnostic score.",
    "review.hpoaPatientComparison": "Patient and disease-phenotype context",
    "review.hpoaPatientComparisonMethod": "Comparison method",
    "review.hpoaOntologyRelease": "Pinned HPO release",
    "review.hpoaPresentVsNot": "Present patient finding overlaps a source NOT assertion",
    "review.hpoaPresentVsZeroFrequency": "Present patient finding overlaps a zero-frequency source observation",
    "review.hpoaPresentVsNotAndFrequency": "Present patient finding overlaps a source NOT assertion and frequency context",
    "review.hpoaPresentVsHpoExcluded": "Present patient finding overlaps the HPO Excluded frequency category (0%)",
    "review.hpoaPresentVsZeroPercent": "Present patient finding overlaps a source frequency of 0%",
    "review.hpoaPresentVsZeroOfN": "Present finding vs. cohort frequency 0/N",
    "review.hpoaZeroFrequencyCaveat": "A zero frequency is not a source NOT assertion; keep the denominator.",
    "review.hpoaAbsentVsReported": "Patient finding marked absent overlaps a disease-annotated feature",
    "review.hpoaPatientTerm": "Patient term",
    "review.hpoaSourceTerm": "Source term",
    "review.hpoaQualifier": "Source qualifier",
    "review.hpoaComparisonReviewOnly": "Potential discrepancies for review; not diagnostic conclusions.",
    "review.hpoaContradictoryPatientTerms": "Patient terms with conflicting recorded states",
    "review.hpoaUnresolvedPatientTerms": "Patient HPO terms not resolved by the pinned ontology",
    "review.hpoaUnresolvedSourceTerms": "Source HPO terms not resolved by the pinned ontology",
    "review.hpoaNonPhenotypicSkipped": "Non-phenotypic HPOA assertions skipped",
    "review.provenance": "Where this comes from",
    "review.resourceId": "Resource ID",
    "review.requestDigest": "Fingerprint of the question sent",
    "review.responseDigest": "Fingerprint of the answer received",
    "review.sourceRecord": "Source record",
    "review.geneDiseaseNone": "No gene–disease context evidence attached.",
    "review.inheritance": "INHERITANCE, PEDIGREE & SEGREGATION",
    "review.family": "Family structure",
    "review.familyHelp": "Family members and relationships.",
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
    "review.inheritanceHelp": "Recorded for review; no ACMG criterion is derived automatically.",
    "review.assessModels": "Record for review",
    "review.noModel": "No model assessment has been recorded.",
    "review.context": "VARIANT, POPULATION & TECHNICAL CONTEXT",
    "review.variant": "Variant",
    "review.gene": "Gene",
    "review.transcriptSelection": "Transcript selection",
    "review.transcriptConsequences": "Transcript consequences",
    "review.annotationOptions": "Annotation options",
    "review.annotationResponseHash": "Fingerprint of the annotation",
    "review.population": "Population observations",
    "review.populationNone": "No population observations.",
    "review.qc": "Technical QC",
    "review.qcNone": "The caller gave no quality values for this variant.",
    "review.assay": "ASSAY & TECHNICAL QUALITY GATE",
    "review.assayProfile": "Assay profile",
    "review.assayHelp": "QC thresholds come from the assigned assay profile.",
    "review.profile": "Profile",
    "review.version": "Version",
    "review.qcGate": "QC gate",
    "review.qcReassessmentRequired": "QC changed; reassessment required before sign-out.",
    "review.qcObsNone": "No technical QC observations recorded for this analysis.",
    "review.qcPolicyRequired": "Gate assessed against the assay profile; missing values remain unavailable.",
    "review.qcMetricName": "QC metric name",
    "review.qcMetricValue": "QC metric value (leave blank if unavailable)",
    "review.qcValueUnavailable": "Unavailable",
    "review.qcUnit": "Unit",
    "review.qcSourceVersion": "Source or policy version",
    "review.qcSourceArtifact": "File it comes from (optional)",
    "review.qcNoArtifact": "No file chosen",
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
    "review.caseWriteRoleHelp": "Requires case write access.",
    "review.signatoryRoleHelp": "Secondary-finding decisions require an authorized laboratory signatory role.",
    "review.evidence": "CLINVAR / CLINGEN / LITERATURE / FUNCTIONAL",
    "review.evidenceNone": "No literature or functional evidence attached.",
    "review.acmg": "ACMG / CLINGEN HUMAN ASSESSMENT",
    "review.linkEvidence": "Link supporting/contradictory evidence",
    "review.selectStrength": "Select criterion strength",
    "review.strengthRequired": "Select an explicit criterion strength before accepting or modifying it.",
    "review.evidenceRequired": "Link at least one evidence record.",
    "review.accept": "Accept",
    "review.modify": "Modify",
    "review.reject": "Reject",
    "review.criteriaNone": "No ACMG criteria recorded.",
    "review.relevance": "CLINICAL RELEVANCE, CONFIRMATION & FOLLOW-UP",
    "review.reportabilityNone": "No reportability decision has been generated.",
    "review.confirmation": "Orthogonal confirmation",
    "review.confirmationHelp": "Required confirmations block report release until completed or waived.",
    "review.confirmationReviewRoleHelp": "Requires clinical reviewer role.",
    "review.confirmationRequired": "Confirmation required",
    "review.saveConfirmation": "Save confirmation",
    "review.followup": "Follow-up plan",
    "review.followupNone": "No variant-specific follow-up actions recorded.",
    "review.addFollowup": "Add follow-up",
    "review.secondary": "Secondary finding governance",
    "review.secondaryHelp": "Governed by the laboratory secondary-findings policy.",
    "review.current": "Current",
    "review.saveDecision": "Save decision",
    "review.signout": "SIGN-OUT GATE & AUDIT TRAIL",
    "review.signoutHelp": "Report finalization requires final classifications and reportability decisions.",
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
    "review.followActionPlaceholder": "Action e.g. genetic counseling",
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
    "session.unavailable": "Unable to verify laboratory access. Case data is hidden until the connection is restored.",
    "session.retry": "Retry access check",
    "development.notice": "Development mode: Firebase configuration absent.",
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
    "dashboard.recentCasesHint": "Open a case for files, analyses, reports and history.",
    "dashboard.viewAllCases": "View all cases",
    "dashboard.lastUpdated": "Updated",
    "dashboard.createCase": "Create a case",
    "dashboard.attention": "Attention",
    "dashboard.notifications": "Notifications",
    "dashboard.unread": "unread",
    "dashboard.noNotifications": "No notifications are available.",
    "dashboard.openNotification": "Open",
    "dashboard.markRead": "Mark read",
    "dashboard.notificationsPreviewLimit": "Latest eight notifications.",
    "dashboard.infrastructure": "Infrastructure",
    "dashboard.capacityUnavailable": "Storage telemetry unavailable",
    "dashboard.capacityUnavailableHint": "Capacity metrics unavailable. Check deployment health.",
    "dashboard.storageNotWritable": "Not writable",
    "dashboard.caseDataUnavailable": "Case worklist unavailable",
    "dashboard.notificationDataUnavailable": "Notifications unavailable",
    "dashboard.actionFailed": "Action failed",
    "dashboard.cases.title": "Cases",
    "dashboard.cases.body": "Case intake and analysis history.",
    "dashboard.cases.link": "Open cases →",
    "dashboard.variant.title": "Variant service",
    "dashboard.variant.body": "Analysis, review, reports and audit.",
    "dashboard.variant.link": "Open workspace →",
    "dashboard.review.title": "Clinical review",
    "dashboard.review.body": "Prioritized interpretation queue with ACMG review.",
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
    "settings.serverControlled": "Reference data and analysis steps are managed on the page Reference data.",
    "settings.activeContext": "ACTIVE CONTEXT",
    "settings.browserContext": "Browser workflow context",
    "settings.caseId": "Case ID",
    "settings.analysisId": "Analysis ID",
    "settings.contextNote": "Updated when a case is selected.",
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
    "public.pricing.trialBody": "Try SIRALOOM in your own laboratory, on your own server and with your own files. No data leaves your laboratory.",
    "public.pricing.trialCta": "Ask for a trial",
    "public.pricing.labTitle": "Laboratory",
    "public.pricing.labBody": "For laboratories moving from evaluation to an operational variant interpretation workflow with organizational access and controlled case work.",
    "public.pricing.labCta": "Talk to us",
    "public.pricing.enterpriseTitle": "Enterprise / On-Premise",
    "public.pricing.enterpriseBody": "For organizations requiring enterprise deployment, governed infrastructure, or an on-premise operating model.",
    "public.pricing.enterpriseCta": "Contact SIRALOOM",
    "public.pricing.note": "Pricing and deployment terms depend on the selected service model, infrastructure requirements, and organizational scope.",
    "auth.local.body": "Sign in with the account issued by your laboratory administrator.",
    "auth.local.help": "Forgotten your password or locked out? Contact your SIRALOOM administrator.",
    "auth.oidc.body": "This SIRALOOM installation uses your organization's single sign-on.",
    "auth.oidc.signIn": "Sign in with your organization",
    "setup.eyebrow": "INSTALLATION SETUP",
    "setup.title": "Set up your SIRALOOM installation",
    "setup.body": "Create the laboratory and its first administrator.",
    "setup.organization": "Laboratory or organization name",
    "setup.displayName": "Your name",
    "setup.confirmPassword": "Confirm password",
    "setup.passwordPolicy": "Use at least {n} characters combining three of: lowercase, uppercase, digits and symbols.",
    "setup.passwordMismatch": "The passwords do not match.",
    "setup.failed": "Setup could not be completed.",
    "setup.create": "Create laboratory and administrator",
    "setup.completeTitle": "Setup is complete",
    "setup.completeBody": "A laboratory already exists. Sign in or request an invitation.",
    "invite.local.body": "Enter the invited email and set a password.",
    "review.pointsTitle": "ACMG/AMP evidence points",
    "review.pointsTotal": "Total",
    "review.pointsPathogenic": "Pathogenic",
    "review.pointsBenign": "Benign",
    "review.pointsStandalone": "BA1 stand-alone benign",
    "review.pointsScale": "Tavtigian 2020: P ≥10 · LP 6–9 · VUS 0–5 · LB −1 to −6 · B ≤−7",
    "review.ruleSet": "Rule set",
    "review.ruleSetBaseline": "ACMG/AMP 2015 + ClinGen SVI",
    "nav.triage": "Variant triage",
    "triage.kicker": "PRIORITIZATION",
    "triage.title": "Variant triage",
    "triage.lead": "Inheritance-aware filters and tiers. Triage does not classify or remove variants.",
    "triage.noAnalysis": "No analysis has been run for this case.",
    "triage.failed": "Triage could not be completed.",
    "triage.model": "Mode of inheritance",
    "triage.model.ANY": "Any",
    "triage.model.AUTOSOMAL_DOMINANT": "Autosomal dominant",
    "triage.model.AUTOSOMAL_RECESSIVE": "Autosomal recessive (incl. possible compound heterozygous)",
    "triage.model.X_LINKED": "X-linked",
    "triage.panel": "Gene panel (comma separated; empty = all genes)",
    "triage.maxAf": "Maximum population frequency",
    "triage.maxAfDefault": "Laboratory default",
    "triage.lowImpact": "Include low-impact consequences",
    "triage.run": "Run triage",
    "triage.candidates": "candidates",
    "triage.analysed": "variants analyzed",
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
    "specs.title": "Rule set",
    "specs.lead": "The numbers and rules your laboratory classifies with, each with its published source.",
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
    "specs.invalidJson": "Intervals and calibration must be valid JSON.",
    "specs.generalInstalled": "General ACMG/AMP specification installed. Configure its criteria with citations, then approve it for automation.",
    "specs.generalExists": "The general ACMG/AMP specification is already installed.",
    "specs.generalHelp": "Genes without a ClinGen expert-panel specification can be assessed with the general ACMG/AMP criteria as refined by the ClinGen SVI Working Group (BA1, PM2_Supporting, calibrated REVEL intervals for PP3/BP4). It is used only after the director configures and approves it.",
    "specs.installGeneral": "Install general ACMG/AMP + ClinGen SVI specification",
    "specs.allOtherGenes": "All genes without a specific specification",
    "specs.reapproveReason": "Approval reason",
    "specs.reapprovalRequired": "Not approved for automated assessment.",
    "specs.approved": "Approved for automation",
    "specs.select": "Open",
    "specs.none": "No ClinGen specifications imported.",
    "panels.title": "Gene panels",
    "panels.lead": "Versioned gene panels from PanelApp or laboratory definitions.",
    "panels.importTitle": "Import from PanelApp",
    "panels.source": "Source",
    "panels.panelId": "PanelApp panel ID",
    "panels.version": "Version",
    "panels.latest": "Latest",
    "panels.offlineFile": "Without internet: file exported from PanelApp (optional)",
    "panels.import": "Import panel",
    "panels.labTitle": "Laboratory panel",
    "panels.name": "Name",
    "panels.genes": "Genes",
    "panels.create": "Create panel",
    "panels.library": "Panel library",
    "panels.greenGenes": "green genes",
    "panels.selected": "Selected for case",
    "panels.useForCase": "Use for current case",
    "triage.panelOverride": "Gene list override",
    "triage.runPrioritisation": "Run Exomiser",
    "triage.prioritisationQueued": "Phenotype prioritization is running. The list is updated when it finishes; you can also leave this page.",
    "triage.prioritisation": "Phenotype prioritization",
    "triage.noPrioritisation": "No phenotype prioritization; ordered by tier, impact and rarity.",
    "triage.col.phenotype": "Phenotype rank",
    "triage.combined": "combined",
    "triage.phenotypeScore": "phenotype",
    "nav.quality": "QC & coverage",
    "nav.reanalysis": "Reanalysis inbox",
    "nav.pedigree": "Pedigree",
    "quality.kicker": "TECHNICAL QUALITY",
    "quality.title": "QC & coverage",
    "quality.lead": "Analysis QC gate and panel gene coverage.",
    "quality.gate": "QC gate",
    "quality.noAssessment": "No QC assessment recorded yet.",
    "quality.observations": "Observations",
    "quality.coverageImport": "Import per-gene coverage",
    "quality.coverageHelp": "Your mosdepth --thresholds output (PREFIX.thresholds.bed.gz, regions named by gene), or a table: gene, % bases ≥ minimum depth, mean depth (optional); tab- or comma-separated.",
    "quality.minDepth": "Minimum depth",
    "quality.coverageFile": "Coverage file",
    "quality.genesRecorded": "genes recorded",
    "quality.records": "Records in the file",
    "quality.recordsHelp": "Every record of the delivered file, and what SIRALOOM did with it. Nothing is dropped silently.",
    "quality.recordsTotal": "records in the file",
    "quality.recordsVariants": "variants interpreted",
    "quality.recordsAll": "Every record was interpreted.",
    "quality.recordKind": "Kind of record",
    "quality.recordCount": "Number",
    "quality.recordHandling": "What happens",
    "quality.recordStated": "Not interpreted here; a statement is needed before the report",
    "quality.recordNamed": "Not interpreted; listed and named in the report",
    "quality.recordInfo": "No variant to interpret; counted only",
    "quality.recordStatement": "How does the laboratory handle these records?",
    "quality.recordStatementPlaceholder": "For example: structural and copy-number calls are assessed by the CNV pipeline under a separate report.",
    "quality.recordStatementSave": "Record statement",
    "quality.recordStatementSaved": "Statement recorded. The report will name these records.",
    "quality.recordStatementRole": "A person who may sign reports must write this statement.",
    "quality.recordStatementDone": "Laboratory statement",
    "quality.recordShow": "Show the records",
    "quality.kind_STRUCTURAL": "Structural variants",
    "quality.kind_COPY_NUMBER": "Copy-number changes",
    "quality.kind_REPEAT_EXPANSION": "Repeat expansions",
    "quality.kind_MITOCHONDRIAL": "Mitochondrial variants",
    "quality.kind_GVCF_UNRESOLVED": "gVCF sites without a clear alternate allele",
    "quality.kind_SPANNING_UNRESOLVED": "Star (*) records whose deletion is not in the file",
    "quality.kind_SYMBOLIC_BESIDE": "Symbolic alleles written beside a variant (the variant itself was interpreted)",
    "quality.kind_TELOMERE": "Telomere coordinates",
    "quality.kind_TELOMERE_AFTER": "Positions after the end of a chromosome",
    "quality.kind_NON_PRIMARY": "Sequences outside the main chromosomes",
    "quality.kind_REFERENCE_ONLY": "Positions equal to the reference",
    "quality.kind_GVCF_REFERENCE_BLOCKS": "gVCF blocks equal to the reference",
    "quality.kind_UNREADABLE": "Unreadable records",
    "quality.kind_NOT_ANNOTATED": "Records the annotation tool declined",
    "quality.coverageGaps": "Coverage gaps in genes in scope",
    "quality.threshold": "Threshold",
    "quality.noPanel": "No panel selected: all reported genes are in scope",
    "family.kicker": "CLINGEN FAMILY EVIDENCE",
    "family.title": "De novo and in trans points calculator",
    "family.denovoHelp": "ClinGen SVI PS2/PM6 v1.1 points. 0.5 Supporting · 1 Moderate · 2 Strong · 4 Very strong.",
    "pedigree.edit": "Correct",
    "pedigree.remove": "Remove",
    "pedigree.removed": "Removed.",
    "pedigree.removeQuestion": "Remove from this family?",
    "pedigree.saveMember": "Save changes",
    "pedigree.cancelEdit": "Cancel",
    "pedigree.genotypes": "Relatives' genotypes",
    "pedigree.genotypesHelp": "Read from the family VCF when an analysis finishes. Read them again after changing family members or their specimens.",
    "pedigree.genotypesRead": "Genotypes recorded for",
    "pedigree.genotypesCandidates": "candidate variants only",
    "pedigree.genotypesMissing": "Not in this VCF",
    "pedigree.genotypesNotRun": "Not read yet.",
    "pedigree.genotypesReading": "Reading…",
    "pedigree.genotypesReadButton": "Read genotypes from the VCF",
    "pedigree.genotypesSlow": "Still reading. Open this page again in a few minutes.",
    "triage.prioritisationDone": "Phenotype prioritization finished; the list below is updated.",
    "triage.prioritisationFailed": "Phenotype prioritization failed",
    "triage.prioritisationRunning": "Exomiser is running…",
    "triage.col.origin": "Inherited from",
    "triage.inTrans": "In trans",
    "triage.mother": "Mother",
    "triage.noCall": "rare variants of the family have no genotype for the patient. They are not listed as findings.",
    "triage.father": "Father",
    "triage.origin.MATERNAL": "Mother",
    "triage.origin.PATERNAL": "Father",
    "triage.origin.DE_NOVO_CANDIDATE": "De novo candidate",
    "triage.origin.AMBIGUOUS": "Both parents",
    "triage.origin.UNKNOWN": "Unknown",
    "triage.origin.MATERNAL_ONE_PARENT_TESTED": "Mother (no genotype for the father)",
    "triage.origin.PATERNAL_ONE_PARENT_TESTED": "Father (no genotype for the mother)",
    "family.segTitle": "Co-segregation calculator (PP1 / BS4)",
    "family.segHelp": "Dominant inheritance, Jarvik & Browning 2016: 3 informative meioses Supporting · 5 Moderate · 7 Strong. Filled from the recorded genotypes; check against the pedigree.",
    "family.segNone": "No relative has both a genotype for this variant and a known affected status.",
    "family.segAffected": "Affected",
    "family.segCarrier": "Carries the variant",
    "family.segObligate": "Obligate carrier",
    "family.segMeioses": "informative meioses",
    "family.pm3Help": "ClinGen SVI PM3 v1.0 points. 0.5 Supporting · 1 Moderate · 2 Strong · 4 Very strong.",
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
    "quality.identityHelp": "Checks the genetic sex against the recorded sex and, for a family, whether the child's genotypes fit the parents.",
    "quality.maxTrioError": "Max trio error rate",
    "quality.maxHetOutlier": "Max heterozygous outside 0.3-0.7",
    "quality.maxHomAltLow": "Max homozygous-alt below 0.9",
    "quality.runIdentity": "Run checks",
    "quality.identityQueued": "Sample identity checks are running.",
    "quality.sample": "Sample",
    "quality.recordedSex": "Recorded sex",
    "quality.inferredSex": "Genetic sex",
    "quality.xSites": "chrX sites",
    "quality.status": "Status",
    "quality.noIdentity": "No sample identity checks have been run for this analysis.",
    "quality.trio": "Trio",
    "quality.alleleBalance": "Contamination screen (heterozygous outside 0.3–0.7 / homozygous below 0.9)",
    "quality.identityMatch": "Genotype fingerprint against the laboratory's other cases",
    "quality.identityMatchWarn": "same genotype as the sample in:",
    "quality.alleleBalanceWarn": "allele balance is skewed; the sample may be contaminated or mixed. Confirm with the laboratory's read-level estimate before reporting.",
    "quality.mendelianErrors": "Mendelian errors",
    "quality.genesWithCoverage": "genes with coverage",
    "quality.meanDepth": "Mean depth",
    "quality.noGaps": "No gene below the threshold",
    "quality.notReported": "No coverage reported",
    "quality.reportNote": "These gaps are listed in the report limitations.",
    "reanalysis.kicker": "REANALYSIS",
    "reanalysis.title": "Reanalysis inbox",
    "reanalysis.lead": "Cases affected by new resource releases or clinical information.",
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
    "pedigree.lead": "Family structure for inheritance and segregation.",
    "pedigree.noCase": "Select a case first.",
    "pedigree.none": "No family members recorded.",
    "pedigree.legend": "Square male · circle female · diamond sex unknown · filled affected · hatched status unknown · arrow proband · ✓ sampled",
    "auth.workspaceContext": "Genomic laboratory workspace",
    "auth.secure": "SECURE ACCESS",
    "auth.login.title": "Sign in",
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
    "auth.accessRestricted": "Account not authorized for a SIRALOOM workspace.",
    "auth.sessionUnavailable": "Unable to verify workspace access. Sign in again.",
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
    "onboarding.orgBody": "Your organization is created with you as administrator.",
    "onboarding.labName": "Laboratory name",
    "onboarding.optional": "optional",
    "onboarding.verifyBody": "Verify your email to continue.",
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
    "onboarding.notVerified": "Email not verified.",
    "onboarding.createFailed": "Unable to create your SIRALOOM workspace.",
    "invite.checking": "Checking invitation…",
    "invite.firebaseMissing": "Firebase authentication is not configured for this deployment.",
    "invite.unavailable": "Invitation unavailable",
    "invite.eyebrow": "SIRALOOM organization access",
    "invite.title": "Accept laboratory invitation",
    "invite.description": "Accepted only by the invited email address.",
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
    "workspace.title": "Variant interpretation workspace",
    "workspace.lead": "Analysis progress, variant evidence, review gates and reports.",
    "workspace.startCase": "Start a case",
    "workspace.caseIdentifier": "Case identifier",
    "workspace.clinicalIndication": "Clinical indication",
    "workspace.registerSpecimen": "Register specimen",
    "workspace.vcfIntake": "VCF intake",
    "workspace.selectSpecimen": "Select a registered specimen…",
    "workspace.vcfSpecimenOptional": "Specimen for this VCF (optional for sites-only files)",
    "workspace.inputPersisted": "The file is saved before the analysis begins.",
    "workspace.registerInput": "Register input",
    "workspace.startAnalysis": "Start analysis",
    "workspace.durableWorkflow": "Workflow",
    "patient.title": "Patient and test order",
    "patient.complete": "Complete for reporting",
    "patient.incomplete": "Two identifiers and ordering clinician required",
    "patient.full_name": "Patient full name",
    "patient.date_of_birth": "Date of birth",
    "patient.sex": "Sex",
    "patient.medical_record_number": "Medical record number",
    "patient.ordering_clinician": "Ordering clinician",
    "patient.ordering_institution": "Ordering institution",
    "patient.requisition_id": "Requisition number",
    "patient.save": "Save",
    "patient.saved": "Patient and order saved.",
    "variants.gnomadQcFailed": "gnomAD filter",
    "variants.gnomadQcFailedHelp": "The gnomAD site failed gnomAD quality filters; its frequency is not used as evidence or to exclude the variant.",
    "policies.independence": "Independent review",
    "policies.independenceDefault": "Default: the same person may approve and sign out",
    "policies.independentApproval": "Classification approval by a person other than the proposer",
    "policies.independentSignout": "Report sign-out by a person other than the preparer",
    "policies.approveIndependence": "Approve review policy",
    "policies.diseaseContext": "ClinGen specification when the case names no disease",
    "policies.diseaseContextDefault": "Default: a disease-scoped expert-panel specification is used only when the case names that disease.",
    "policies.diseaseContextMode": "Policy",
    "policies.diseaseRequire": "Require the case to name the disease",
    "policies.diseaseAssume": "Use the gene's single expert-panel specification and its disease scope (recorded as assumed; reviewer confirms)",
    "policies.approveDiseaseContext": "Approve disease-context policy",
    "policies.lofTitle": "Loss of function as disease mechanism (PVS1)",
    "policies.lofDefault": "No genes established: under the general specification PVS1 stays with the reviewer.",
    "policies.lofGenes": "genes",
    "policies.lofFile": "Gene list: ClinGen's file ClinGen_gene_curation_list_GRCh38.tsv, or your own (JSON)",
    "policies.lofLoaded": "{count} genes loaded for review.",
    "policies.approveLof": "Approve LoF gene list",
    "resources.supersedeConfirm": "Activate this resource and supersede the one currently active? Analyses already run keep the resource they used.",
    "readiness.title": "System readiness",
    "readiness.intro": "Everything an analysis depends on, checked daily and before every analysis and reanalysis. An analysis is not queued while a required item fails.",
    "readiness.run": "Run check now",
    "readiness.running": "Checking…",
    "readiness.loadFailed": "Readiness check could not run",
    "readiness.status.READY": "Ready",
    "readiness.status.READY_WITH_WARNINGS": "Ready, with warnings",
    "readiness.status.NOT_READY": "Not ready",
    "readiness.counts": "{pass} passed · {warn} warnings · {fail} failed",
    "readiness.checkedAt": "Checked",
    "readiness.showPassing": "Show passing checks",
    "readiness.allPass": "Every check passed.",
    "readiness.check.PASS": "Pass",
    "readiness.check.WARN": "Warning",
    "readiness.check.FAIL": "Fail",
    "readiness.fix": "How to fix",
    "cutoffs.title": "Expert-panel frequency cut-offs",
    "cutoffs.intro": "SIRALOOM drafted each panel's PM2, BA1 and BS1 cut-off from the published sentence shown beside it. Nothing is used until you tick it and approve. Rules written as allele counts stay with the reviewer.",
    "cutoffs.counts": "{proposed} ready to approve · {choose} need you to choose · {manual} stay manual",
    "cutoffs.selectProposed": "Select all ready proposals",
    "cutoffs.criterion": "Criterion",
    "cutoffs.value": "Proposed cut-off",
    "cutoffs.source": "Published sentence",
    "cutoffs.notFrequency": "Stated as allele counts or absence: applied by the reviewer",
    "cutoffs.cannotCite": "Cannot be cited exactly",
    "cutoffs.reason": "Approval reason",
    "cutoffs.reference": "Validation reference",
    "cutoffs.policyReference": "SOP for laboratory-defined minimum allele number",
    "cutoffs.apply": "Approve {n} cut-offs",
    "cutoffs.applied": "{n} cut-offs configured and approved",
    "cutoffs.notApplied": "Not applied",
    "candidates.title": "Most likely diagnosis",
    "candidates.intro": "Genes ranked for curation across dominant, recessive and X-linked inheritance. Every point of the score is shown with its reason. This orders your review; it is not a diagnosis.",
    "candidates.run": "Rank candidate genes",
    "candidates.none": "No candidate passed triage.",
    "candidates.score": "Score",
    "candidates.part.classification": "classification",
    "candidates.part.tier": "tier",
    "candidates.part.phenotype": "phenotype",
    "candidates.part.inheritance": "inheritance",
    "candidates.part.family": "family",
    "phenotypeIntake.noteSection": "From the clinical note",
    "phenotypeIntake.noteHelp": "Paste the referral or clinic note. SIRALOOM finds HPO terms written in it (negations and relatives' findings are recognized). Nothing is recorded until you accept a term; then only its sentence is kept, not the whole note.",
    "phenotypeIntake.noteFind": "Find HPO terms",
    "phenotypeIntake.noteAccept": "Accept",
    "phenotypeIntake.noteAdded": "Added",
    "phenotypeIntake.noteUnavailable": "No approved HPO release is available for this laboratory.",
    "triage.col.inHouse": "Other cases in this lab",
    "reports.clinvarExport": "ClinVar submission file",
    "reports.clinvarExportHelp": "Your laboratory's signed classifications in the ClinVar Submission API format; review it and submit with your ClinVar organization account. No patient data is included.",
    "reports.clinvarExported": "{n} variants written to the ClinVar submission file",
    "reports.clinvarSkipped": "skipped (no final class or no HGVS)",
    "work.title": "Work in progress",
    "work.unavailable": "Work summary unavailable",
    "work.target": "Turnaround target (days)",
    "work.stage.NO_ANALYSIS": "No analysis yet",
    "work.stage.ANALYSING": "Analyzing",
    "work.stage.NEEDS_ATTENTION": "Needs attention",
    "work.stage.IN_REVIEW": "In review",
    "work.stage.AWAITING_SIGN_OUT": "Awaiting sign-out",
    "work.stage.SIGNED": "Signed",
    "work.tat": "Last 90 days: {n} cases signed · median {median} days · 90th percentile {p90} days · {within}% within target",
    "work.overdue": "open cases past the target",
    "work.overdueOne": "past target",
    "work.case": "Case",
    "work.stage": "Stage",
    "work.age": "Waiting",
    "work.days": "days",
    "reports.signingOut": "Signing out: the signed PDF is being produced and recorded. This can take a minute while analyses are running.",
    "integration.title": "LIMS and hospital integration",
    "integration.intro": "Orders from the laboratory's LIMS or hospital interface engine create cases automatically; signed reports are sent back. The interface engine authenticates with an integration key.",
    "integration.loadFailed": "Integration settings could not be loaded.",
    "integration.actionFailed": "The action did not complete.",
    "integration.keys": "Integration keys",
    "integration.keyName": "Name",
    "integration.keyPrefix": "Key",
    "integration.lastUsed": "Last used",
    "integration.status": "Status",
    "integration.revoke": "Revoke",
    "integration.createKey": "Create integration key",
    "integration.newKey": "New integration key",
    "integration.newKeyNote": "Copy it into the interface engine now. SIRALOOM keeps only its fingerprint and cannot show it again.",
    "integration.testCodes": "Test codes",
    "integration.testCodesNone": "No test codes mapped: orders are refused until the laboratory maps its test codes to analysis profiles.",
    "integration.testCodesFile": "Test-code list (file from your IT department or SIRALOOM support)",
    "integration.codesLoaded": "{count} test codes loaded for review.",
    "integration.approveCodes": "Approve test-code mapping",
    "integration.delivery": "Result delivery",
    "integration.deliveryNone": "No result destination: signed reports are not sent to the LIMS.",
    "integration.format": "Format",
    "integration.transport": "Transport",
    "integration.url": "Destination URL",
    "integration.host": "Host",
    "integration.port": "Port",
    "integration.receivingApp": "Receiving application",
    "integration.receivingFacility": "Receiving facility",
    "integration.includePdf": "Include the signed PDF",
    "integration.approveDelivery": "Approve result delivery",
    "integration.log": "Message log",
    "integration.logEmpty": "No messages yet.",
    "integration.time": "Time",
    "integration.direction": "Direction",
    "integration.messageType": "Message",
    "integration.order": "Order",
    "integration.detail": "Detail",
    "integration.inbound": "Order received",
    "integration.outbound": "Result sent",
    "integration.attempts": "Attempts",
    "integration.retry": "Retry",
    "integration.retryQueued": "The result is queued for delivery again.",
    "policies.geneCriteriaTitle": "Gene-level criteria (PP2, BP1, BS2, PM1)",
    "policies.geneCriteriaDefault": "No genes curated: under the general specification PP2, BP1, BS2 and PM1 stay with the reviewer.",
    "policies.geneCriteriaFile": "Gene list for PP2, BP1, BS2 and PM1 (file)",
    "policies.approveGeneCriteria": "Approve gene-level criteria",
    "workspace.interpretationSummary": "Variant interpretation for the report (optional)",
    "workspace.interpretationPlaceholder": "Summary of the evidence and conclusion, as it should appear on the report. If left empty, the approval reason is printed.",
    "policies.labIdentity": "Report laboratory identity and statements",
    "policies.labIdentityDefault": "Not configured: reports show the organization name only, with the standard residual-risk statement.",
    "policies.labName": "Laboratory name",
    "policies.labAddress": "Address",
    "policies.labContact": "Contact (telephone, email)",
    "policies.labDirector": "Laboratory director",
    "policies.labAccreditations": "Accreditations (one per line, e.g. CAP number, ISO 15189)",
    "policies.labMethodology": "Assay methodology statement (laboratory-validated wording)",
    "policies.labNegative": "Negative-result and residual-risk statement",
    "policies.approveLabIdentity": "Approve report identity",
    "reports.signoutReason": "Sign-out statement",
    "reports.signoutReasonPlaceholder": "Basis for releasing this report",
    "variants.scopeCandidates": "Candidates to classify",
    "variants.title": "Analyzed variants",
    "variants.scope": "Scope",
    "variants.scopeCoding": "Coding and splice",
    "variants.scopeAll": "All",
    "variants.gene": "Gene",
    "variants.maxAf": "Max gnomAD AF",
    "variants.variant": "Variant",
    "variants.consequence": "Consequence",
    "variants.protein": "Protein",
    "variants.gnomad": "gnomAD AF",
    "variants.clinvar": "ClinVar",
    "variants.classification": "Classification",
    "variants.review": "Review",
    "variants.loading": "Loading variants…",
    "variants.noneMatch": "No variants match the filters.",
    "variants.previous": "Previous",
    "variants.next": "Next",
    "quality.metricRecorded": "QC metric recorded.",
    "quality.assessed": "QC assessment recorded",
    "quality.noAssay": "No assay QC profile is attached to this analysis.",
    "quality.value": "Value",
    "quality.source": "Source",
    "quality.recordMetric": "Record metric",
    "quality.reviewNote": "Reviewer note",
    "quality.assess": "Assess against profile",
    "assays.title": "Assay QC profiles",
    "assays.name": "Assay",
    "assays.version": "Version",
    "assays.type": "Type",
    "assays.rules": "Acceptance criteria",
    "assays.status": "Status",
    "assays.none": "No assay profiles defined.",
    "assays.new": "New assay profile",
    "assays.metric": "Metric",
    "assays.direction": "Rule",
    "assays.threshold": "Threshold",
    "assays.minimum": "Minimum",
    "assays.maximum": "Maximum",
    "assays.severity": "Outcome if not met",
    "assays.removeRule": "Remove",
    "assays.addRule": "Add criterion",
    "assays.create": "Create profile",
    "assays.created": "Assay profile created.",
    "assays.dir.MIN": "At least",
    "assays.dir.MAX": "At most",
    "assays.dir.RANGE": "Within range",
    "assays.dir.EXACT": "Equal to",
    "nav.assays": "Assay QC profiles",
    "panels.none": "No panels in the library.",
    "pedigree.colMember": "Member",
    "pedigree.colRelationship": "Relationship",
    "pedigree.colSex": "Sex",
    "pedigree.colStatus": "Affected status",
    "pedigree.colSampled": "Sampled",
    "pedigree.proband": "Proband",
    "pedigree.recordFamily": "Record family members",
    "pedigree.recordHelp": "Record the proband and each relative below, linking sampled members to their specimen.",
    "pedigree.specimen": "Specimen",
    "pedigree.notSampled": "Not sampled",
    "pedigree.addMember": "Add member",
    "pedigree.parent": "Parent",
    "pedigree.child": "Child",
    "pedigree.addRelationship": "Link parent and child",
    "pedigree.memberSaved": "Family member recorded.",
    "pedigree.relationshipSaved": "Parent-child link recorded.",
    "settings.you": "you",
    "settings.ownRole": "You cannot change your own role. Ask another administrator or director.",
    "settings.confirmMemberChange": "Change this person's access now?",
    "common.allowedRoles": "Allowed for",
    "cases.newCase": "New case",
    "cases.continueIntake": "Continue intake",
    "cases.allCases": "All cases",
    "dashboard.colCase": "Case",
    "dashboard.colStatus": "Status",
    "dashboard.colAnalysis": "Latest analysis",
    "dashboard.colSpecimens": "Specimens",
    "dashboard.open": "Open",
    "caseTabs.analysisVersion": "Analysis",
    "caseAccess.member": "Member",
    "caseAccess.role": "Role",
    "caseTabs.overview": "Overview",
    "caseTabs.clinical": "Clinical",
    "caseTabs.family": "Family",
    "caseTabs.analysis": "Analysis",
    "caseTabs.quality": "Quality",
    "caseTabs.triage": "Triage",
    "caseTabs.variants": "Variants",
    "caseTabs.review": "Review",
    "caseTabs.reportability": "Reportability",
    "caseTabs.report": "Report",
    "caseTabs.audit": "Audit",
    "caseTabs.allCases": "Cases",
    "caseTabs.label": "Case",
    "caseTabs.urgent": "Urgent",
    "caseTabs.markUrgent": "Mark as urgent",
    "caseTabs.priorityHelp": "Urgent cases that are waiting start before routine ones.",
    "caseTabs.queuePlace": "Place in queue:",
    "caseTabs.archive": "Archive",
    "caseTabs.archived": "Archived",
    "caseTabs.archivedHelp": "Frees disk space. Files, reviewed and candidate variants, evidence, reports and the audit trail are kept.",
    "caseTabs.archiveConfirm": "Archive this analysis? The full list of ordinary variants is removed and can be made again only by a reanalysis. The report, reviewed and candidate variants, evidence and files are kept.",
    "navGroups.work": "WORK",
    "navGroups.laboratory": "LABORATORY",
    "workspace.productName": "Variant",
    "cases.validationInProgress": "validation in progress…",
    "workspace.candidatesInScope": "candidates",
    "policies.eyebrow": "LABORATORY POLICY",
    "policies.title": "Validated pipelines and interpretation scope",
    "policies.loadFailed": "Unable to load laboratory policies.",
    "policies.saved": "Policy version approved.",
    "policies.saveFailed": "Unable to approve policy.",
    "policies.versionRequired": "Caller version required ('*' for any).",
    "policies.lastPipeline": "At least one validated pipeline must remain.",
    "policies.removeReasonPrompt": "Reason for removing this pipeline (minimum 10 characters)",
    "policies.callerPipelines": "Validated caller pipelines",
    "policies.callerProfile": "Caller",
    "policies.callerVersion": "Version",
    "policies.acceptedDeviations": "Accepted field conventions",
    "policies.anyVersion": "Any version",
    "policies.remove": "Remove",
    "policies.noPipelines": "No validated pipelines. Files with caller-specific conventions require director review.",
    "policies.deviationField": "FORMAT field",
    "policies.deviationStatus": "Convention",
    "policies.sop": "SOP reference",
    "policies.reason": "Reason (minimum 10 characters)",
    "policies.approvePipeline": "Approve pipeline",
    "policies.candidateScope": "Classification scope",
    "policies.defaultScope": "Default: clinical candidates, population AF ≤ 5%",
    "policies.scopeMode": "Variants classified",
    "policies.scopeClinical": "Clinical candidates (coding/splice, rare)",
    "policies.scopeAll": "All variants",
    "policies.maxAf": "Maximum population AF",
    "policies.approveScope": "Approve scope",
    "policies.history": "Version history",
    "audit.analysesCount": "analyses",
    "dashboard.apiError": "API error",
    "triage.dataVersion": "data",
    "audit.casesCount": "cases",
    "audit.eventsCount": "events",
    "audit.casesLoadFailed": "Unable to load cases.",
    "audit.historyLoadFailed": "Unable to load audit history.",
    "reports.signedSha": "Fingerprint of the signed report",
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
    "cases.specimenRequired": "Enter the specimen identifier and the sample name used in the file.",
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
    "review.s05b": "06 · LITERATURE / PREDICTION SCORES / FUNCTIONAL",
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
    "workspace.pageError": "This page could not be shown",
    "workspace.pageErrorHelp": "Your saved work is not affected. Try again; if it happens again, tell your administrator and give this text:",
    "workspace.pageErrorRetry": "Try again",
    "workspace.ownEvidence": "Add your own evidence",
    "workspace.ownEvidenceHelp": "A paper, a family result or a laboratory result. It can then be linked to a criterion.",
    "workspace.ownEvidenceType": "Kind of evidence",
    "workspace.ownEvidenceSource": "Source (for example a PMID)",
    "workspace.ownEvidenceStatement": "What it shows",
    "workspace.ownEvidenceSave": "Save evidence",
    "workspace.ownEvidenceSaved": "Evidence saved. You can link it to a criterion.",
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
    "cases.sameFileTitle": "This exact file is already used in another case",
    "cases.sameFileExplain": "Expected when one family VCF is shared by relatives' cases; otherwise check that this is the right patient's file. Other cases:",
    "cases.callerReviewExplain": "Caller-specific field convention (e.g. DRAGEN Phred-scaled GP). Requires laboratory director acceptance under the pipeline SOP.",
    "cases.callerReviewAccept": "Accept as laboratory director",
    "cases.callerReviewSopPrompt": "SOP reference for the validated caller pipeline:",
    "cases.callerReviewRecorded": "Caller review recorded. The file can now be analyzed.",
    "workspace.cancelAnalysis": "Cancel analysis",
    "workspace.downloadFhir": "Download FHIR (EHR/LIS)",
    "workspace.resumeAnalysis": "Resume analysis",
    "workspace.resumeAnalysisHelp": "Runs the analysis again from the step that stopped; completed steps are kept.",
    "workspace.analysisResumed": "Analysis queued to resume from the step that stopped.",
    "workspace.cancelReasonPrompt": "Reason for canceling this analysis (recorded in the audit trail):",
    "workspace.cancelRequested": "Cancellation requested. The analysis stops at the next safe point.",
    "workspace.analysisCancelled": "Analysis canceled.",
    "workspace.analysisCancelFailed": "Unable to cancel the analysis.",
    "workspace.checkpointPersisted": "Progress is saved; a restart continues from here",
    "workspace.analyzedVariants": "Analyzed variants",
    "workspace.waitingAnalysis": "Waiting for a completed analysis",
    "workspace.variantsWillPopulate": "Populated after annotation.",
    "workspace.completeReport": "COMPLETE VARIANT REPORT",
    "workspace.allAnalyzedVariants": "All analyzed variants",
    "workspace.completeReportLead": "Laboratory inspection view; separate from the clinical report.",
    "workspace.downloadCsv": "Download CSV",
    "workspace.downloadJson": "Download JSON",
    "workspace.noCompleteDataset": "No complete variant dataset yet",
    "workspace.completeDatasetPending": "Available after annotation.",
    "workspace.first100Note": "First 100 rows. Download CSV/JSON for the full dataset.",
    "workspace.variantEvidence": "Variant evidence",
    "workspace.noVariantSelected": "No variant selected",
    "workspace.selectVariantAfterAnalysis": "Select a variant after analysis completion.",
    "workspace.canonical": "Canonical",
    "workspace.normalization": "Normalization",
    "workspace.noEvidence": "No evidence records yet",
    "workspace.humanDecisionWorkspace": "Clinical review workspace",
    "workspace.reviewPending": "Review becomes available after interpretation",
    "workspace.uploading": "Uploading",
    "labImport.open": "Import from laboratory storage",
    "labImport.title": "Laboratory storage",
    "labImport.help": "VCFs written by your sequencing pipeline to the laboratory share. The file is read in place and never moved or changed.",
    "labImport.notConfigured": "No laboratory storage is configured for this installation (LAB_IMPORT_ROOTS).",
    "labImport.importing": "Importing… large files take a few minutes.",
    "labImport.close": "Close",
    "labImport.up": "Up",
    "labImport.empty": "No folders or VCF files here.",
    "labImport.import": "Import",
    "workspace.reviewNoAccess": "You do not have variant review access on this case",
    "workspace.reviewNoAccessHint": "Classification proposals and approvals need a reviewer role and a review grant on the case team. Ask the lab director.",
    "workspace.automatedOutputProposed": "Computational output is proposed until reviewed.",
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
    "workspace.reportPending": "Create the draft on the Reportability tab when the review is finished.",
    "workspace.reportSignoutReason": "Report sign-out rationale",
    "workspace.reportSignoutReasonRequired": "Enter the rationale for authorizing this report version.",
    "workspace.reportSignoutRoleHelp": "Your laboratory role cannot authorize report sign-out.",
    "workspace.reportSignoutRoleChecking": "Checking report authorization…",
    "workspace.finalizeReport": "Finalize report",
    "workspace.downloadPdf": "Download PDF",
    "workspace.caseTimeline": "Case timeline",
    "workspace.auditReconstructable": "Workflow actions are recorded in the case history.",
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
    "workspace.manualClassificationHelp": "SIRALOOM did not store a class for this variant: a person decides. Check the proposed criteria below, then record the class with your reason and the evidence.",
    "workspace.manualClassificationResult": "Proposed classification",
    "workspace.manualClassificationEvidence": "Supporting evidence",
    "workspace.manualClassificationRationale": "Manual rationale",
    "workspace.manualClassificationSubmit": "Save manual proposal",
    "workspace.manualClassificationSaved": "Manual proposal saved. Review and approval required.",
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
    "workspace.analysisQueued": "Analysis queued.",
    "workspace.analysisStartFailed": "Analysis start failed.",
    "workspace.reviewStarted": "Review started.",
    "workspace.reviewReasonRequired": "A review reason is required.",
    "workspace.reasonRequired": "A reason is required.",
    "workspace.moreEvidenceRequested": "More evidence requested; classification remains pending.",
    "workspace.approvalReasonRequired": "An approval reason is required.",
    "workspace.classificationApproved": "Classification approved.",
    "workspace.reportFinalized": "Report finalized.",
    "workspace.reportFinalizationFailed": "Report finalization failed.",
    "workspace.reportRefreshFailed": "Sign-out recorded; status refresh failed.",
    "workspace.exportQueued": "Case-history export queued.",
    "workspace.exportFailed": "Case export failed.",
    "workspace.backendReconnectingPrefix": "Backend reconnecting: ",
    "workspace.connectionUnavailable": "connection unavailable",
    "workspace.inputRegisteredPrefix": "File received and saved.",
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
    "workspace.specimenSection": "Specimens",
    "workspace.blood": "Blood",
    "workspace.saliva": "Saliva",
    "workspace.buccal": "Buccal",
    "workspace.other": "Other",
    "workspace.inputSection": "INPUT",
    "workspace.phaseOne": "Phase 1",
    "workspace.choose": "Choose",
    "workspace.artifactId": "Artifact ID",
    "workspace.executionSection": "Analyses",
    "workspace.interpretationSection": "INTERPRETATION",
    "workspace.position": "Position",
    "workspace.refAlt": "Ref / Alt",
    "workspace.build": "Genome version",
    "workspace.review": "Review",
    "workspace.selected": "Selected",
    "workspace.open": "Open",
    "workspace.evidenceSection": "EVIDENCE",
    "workspace.reviewSection": "Review",
    "workspace.decisionHistory": "DECISION HISTORY",
    "workspace.reportSection": "Report",
    "workspace.auditSection": "AUDIT & PROVENANCE",
    "workspace.auditLead": "Workflow, resource, evidence, review and report events.",
    "workspace.footer": "Results are subject to laboratory review and validation.",
    "workspace.reanalysisTitle": "Reanalysis",
    "workspace.reanalysisLead": "Creates a new analysis version; the completed analysis is unchanged.",
    "workspace.reanalysisRequest": "Request reanalysis",
    "workspace.reanalysisNotification": "A resource update may affect a completed case.",
    "workspace.reanalysisAffected": "Earliest affected stage",
    "workspace.markRead": "Mark read",
    "reports.validationDisclaimer": "Software validation does not replace laboratory validation, accreditation or regulatory authorization.",
    "nav.resources": "Reference data",
    "resources.eyebrow": "Laboratory configuration",
    "resources.title": "Reference data",
    "resources.lead": "The published data every analysis relies on: which release is in use, and how to install a new one.",
    "resources.refresh": "Refresh",
    "resources.catalog": "Resource registry",
    "resources.register": "Register a resource",
    "resources.registerHelp": "New resources enter as candidates.",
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
    "resources.qualificationBlocked": "Qualification failed. Resolve the listed blockers.",
    "resources.qualificationRunning": "The check is running. This page looks for the result every 15 seconds.",
    "resources.approvalRequested": "Approval request created.",
    "resources.approvalDecided": "Approval decision recorded.",
    "resources.activated": "Resource activation requested.",
    "resources.apiUnavailable": "The resource API could not be reached.",
    "resources.lifecycleNote": "Register → stage → qualify → approve → activate",
    "resources.stagingGap": "A download needs three things from the publisher: an allowed address, the file fingerprint (SHA-256) and the file size.",
    "resources.profiles": "Built-in analysis profiles",
    "resources.profileHelp": "Profiles define the capabilities each analysis requires.",
    "resources.requiredCapabilities": "Required capabilities",
    "resources.accessPolicy": "Lab resource policy",
    "resources.candidateOnly": "Candidate only",
    "resources.organization": "Organization",
    "resources.sourceExecutionMetadata": "Source and execution metadata",
    "resources.sourceExecutionHelp": "Source and execution contracts as JSON. No secrets.",
    "resources.loadError": "Unable to load resource data.",
    "resources.operationFailed": "Resource operation failed.",
    "resources.providerFailures": "Scientific provider discovery failures",
    "resources.providerFailureRecords": "provider failure records",
    "resources.providerFailuresHelp": "Recent discovery failures from the audit trail.",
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
    "workspace.pipelineName": "SIRALOOM Germline SNV/Indel Pipeline",
    "workspace.pipelineValidated": "The same pipeline is used for every case. Your laboratory validates it with samples of its own.",
    "workspace.technicalDetails": "Technical details",
    "workspace.assayProfile": "Laboratory assay QC profile",
    "workspace.noClinicalAssay": "No assay selected · analytical evaluation only",
    "workspace.assayQcGateNotice": "Report sign-out requires an active assay profile and a PASS QC assessment.",
    "workspace.preflightTitle": "Check of the reference data",
    "workspace.preflightBlocked": "Not started: something is missing",
    "workspace.preflightReady": "Resource plan ready",
    "workspace.preflightDetails": "Inspect stage readiness and selected resources",
    "workspace.preflightIssues": "Resource issues",
    "workspace.preflightNoIssues": "All reference data needed is ready.",
    "cnv.kind": "What is analyzed",
    "cnv.kindSmall": "Small variants (SNV and indel)",
    "cnv.kindCnv": "Copy-number variants",
    "cnv.kindHelp": "The file must hold the copy-number calls of your caller. Sources: gene list, ClinGen dosage sensitivity, gnomAD-SV.",
    "cnv.facts": "Copy-number variant",
    "cnv.change": "Change",
    "cnv.loss": "Loss",
    "cnv.gain": "Gain",
    "cnv.copies": "copies:",
    "cnv.place": "Position",
    "cnv.uncertain": "Uncertainty of start / end",
    "cnv.population": "Population",
    "cnv.populationMissing": "gnomAD-SV is not installed",
    "cnv.populationNone": "No population variant that covers this one",
    "cnv.regions": "Regions curated by ClinGen",
    "cnv.region": "Region",
    "cnv.covered": "Covered",
    "cnv.hi": "Loss score",
    "cnv.ts": "Gain score",
    "cnv.genes": "Protein-coding genes",
    "cnv.part": "Affected part",
    "cnv.whole": "Whole gene",
    "cnv.exon": "Exon",
    "cnv.intron": "Intron only",
    "cnv.all": "Show all genes",
    "cnv.fewer": "Show fewer",
    "cnv.scoreHelp": "ClinGen scores: 3 sufficient evidence, 2 some, 1 little, 0 none, 30 recessive disease, 40 dosage sensitivity unlikely.",
    "cnv.points": "Points (ACMG/ClinGen 2020)",
    "cnv.total": "Sum",
    "cnv.limits": "0.99 or more: pathogenic. 0.90 to 0.98: likely pathogenic. -0.90 to -0.98: likely benign. -0.99 or less: benign. Between: uncertain significance.",
    "cnv.criterion": "Criterion",
    "cnv.meaning": "Meaning",
    "cnv.value": "Points",
    "cnv.basis": "Basis",
    "cnv.basisHelp": "Publications, cases or family findings",
    "cnv.proposed": "proposed",
    "cnv.check": "please check",
    "cnv.counts": "counts",
    "cnv.remove": "Remove",
    "cnv.removed": "Removed by the reviewer:",
    "cnv.add": "Add a criterion",
    "cnv.why": "Why are the points changed?",
    "cnv.save": "Save points",
    "cnv.manual": "SIRALOOM proposes points from gene content, ClinGen and population data only. Enter published cases (section 4), predictors (2H) and the family (section 5) yourself.",
    "cnv.calls": "Copy-number calls",
    "cnv.toDecide": "to decide",
    "cnv.decision": "Decision",
    "cnv.decision.CANDIDATE": "Needs a decision",
    "cnv.decision.COMMON": "Common in the population",
    "cnv.decision.NO_EXON": "No exon or known region",
    "cnv.decision.OUTSIDE_PANEL": "Outside the gene panel",
    "cnv.leftOut": "Records that were not read as a call",
    "pgx.title": "Genes and medicines",
    "pgx.add": "Add a result for genes and medicines (pharmacogenomics, HLA)",
    "pgx.addHelp": "Files: DRAGEN targeted.json or .hla.tsv, the calls table of PharmCAT (.report.tsv), or a table with gene and genotype. Or type in the genotypes.",
    "pgx.allGenes": "All",
    "pgx.formHelp": "Both chromosomes with a slash, for example *1/*2. HLA also as \"*57:01 negative\".",
    "pgx.change": "Medicines with special advice",
    "pgx.noChange": "No medicine with special advice by the examined genes.",
    "pgx.medicine": "Medicine",
    "pgx.advice": "Advice of CPIC",
    "pgx.strength": "Strength",
    "pgx.strength.Optional": "Optional",
    "pgx.strength.Moderate": "Moderate",
    "pgx.strength.Strong": "Strong",
    "pgx.notExamined": "Not examined",
    "pgx.usual": "Medicines with the usual advice",
    "pgx.uncertain": "No advice, because a gene has no certain result",
    "pgx.noAdvice": "CPIC gives no advice for this result",
    "pgx.quoted": "The advice is quoted word for word from CPIC, in English. Newer advice may exist at www.clinpgx.org. A person decides and signs the report.",
    "genes.category.USUAL": "Usual",
    "genes.category.CHANGES_MEDICINES": "Changes medicines",
    "policies.pgx": "Pharmacogenomic interpretation",
    "policies.pgxHelp": "Genes that change the effect of medicines, and HLA alleles with a risk of severe reactions. Off until your laboratory has compared its caller or method with samples of known result.",
    "chromosomes.title": "Number of chromosomes",
    "chromosomes.chromosome": "Chromosome",
    "chromosomes.classHelp": "The proposal comes from publications about this chromosome; you decide.",
    "chromosomes.add": "Add a result about the number of chromosomes",
    "chromosomes.addHelp": "Missing or additional whole chromosomes, also in a part of the cells. Files: DRAGEN ploidy.vcf.gz or ploidy_estimation_metrics.csv, GATK contig_ploidy.tsv. Or type in the result, for example of a karyotype, FISH or QF-PCR.",
    "chromosomes.sexOrdered": "X and Y were ordered too. Without this mark their result is not read.",
    "chromosomes.methodExample": "Karyotype, 30 cells",
    "chromosomes.examined": "Examined chromosomes (without X and Y)",
    "chromosomes.all": "1 to 22",
    "chromosomes.none": "None, only X and Y",
    "chromosomes.changes": "Changed chromosomes",
    "chromosomes.noChanges": "None entered: all examined chromosomes have two copies.",
    "chromosomes.copies": "Copies",
    "chromosomes.percent": "Share of the cells, %",
    "chromosomes.addChange": "Add a chromosome",
    "chromosomes.sexLines": "Cell lines of X and Y (together 100%)",
    "chromosomes.karyotype": "Karyotype",
    "chromosomes.addLine": "Add a second cell line",
    "genes.category.CHANGED": "Abnormal number",
    "genes.category.NOT_READ": "Not read",
    "policies.chromosomes": "Chromosome number interpretation",
    "policies.chromosomesHelp": "Missing and additional whole chromosomes, also in a part of the cells. Off until your laboratory has compared its caller or method with samples of known result.",
    "genes.ordered": "Which genes were ordered? Nothing is read of the others",
    "genes.name.SMN1": "SMN1 (spinal muscular atrophy)",
    "genes.name.HBA": "Alpha-globin (alpha-thalassemia)",
    "genes.name.CYP21A2": "CYP21A2 (congenital adrenal hyperplasia)",
    "genes.name.GBA1": "GBA1 (Gaucher; risk of Parkinson)",
    "genes.name.PMS2": "PMS2 (Lynch syndrome; cancer risk)",
    "genes.side1": "Changes, first chromosome",
    "genes.side2": "Changes, second chromosome",
    "genes.sideHelp": "For example c.955C>T, or deletion. Several with a comma. Empty: none found.",
    "genes.phased": "It is proven that they lie on two chromosomes (for example by testing the parents)",
    "genes.total.CYP21A2": "Copies of CYP21A2 and CYP21A1P together",
    "genes.total.GBA1": "Copies of GBA1 and GBAP1 together",
    "genes.total.PMS2": "Copies of PMS2 (exons 11 to 15)",
    "rearrangements.kind": "Inversions, translocations, insertions, mobile elements",
    "rearrangements.kindHelp": "Needs the VCF of a structural-variant caller, for example Manta, DRAGEN or DELLY, or of a caller for mobile elements, for example MELT or xTea. Losses and gains belong to the copy-number analysis.",
    "rearrangements.noElements": "The file names no mobile elements (Alu, LINE-1, SVA). Your caller may not look for them; MELT and xTea do.",
    "rearrangements.change": "Change",
    "rearrangements.others": "Others that were examined",
    "rearrangements.notShown": "Nobody has to decide on these",
    "rearrangements.noPopulation": "gnomAD-SV is not installed, so common changes and frequent errors stay in the list.",
    "rearrangements.classHelp": "There is no point system for these changes. The proposal depends on the broken gene; you decide.",
    "policies.rearrangements": "Rearrangement interpretation",
    "policies.rearrangementsHelp": "Inversions, translocations and insertions. Off until your laboratory has compared its caller with samples of known result.",
    "repeats.kind": "Repeat expansions",
    "repeats.kindHelp": "Needs the VCF of a repeat caller: ExpansionHunter, DRAGEN or TRGT. With a gene panel only its genes are examined.",
    "repeats.count": "Repeats",
    "repeats.ranges": "Limits",
    "repeats.normalTo": "Normal up to",
    "repeats.diseaseFrom": "Disease from",
    "repeats.missing": "Not in the file, not examined",
    "repeats.category.NORMAL": "Normal",
    "repeats.category.INTERMEDIATE": "Between normal and disease",
    "repeats.category.REDUCED": "Uncertain disease range",
    "repeats.category.PREMUTATION": "Premutation",
    "repeats.category.EXPANDED": "Disease range",
    "repeats.category.CARRIER": "Carrier",
    "repeats.category.SIZE_UNCERTAIN": "Length uncertain",
    "repeats.category.MOTIF_UNKNOWN": "Motif unknown",
    "repeats.category.NO_RESULT": "No reliable result",
    "policies.repeats": "Repeat expansion interpretation",
    "policies.repeatsHelp": "Off until your laboratory has compared its repeat caller with samples of known repeat length.",
    "genes.title": "Duplicated genes",
    "genes.method": "Method",
    "genes.result": "Result",
    "genes.meaning": "Meaning",
    "genes.category.NORMAL": "Normal",
    "genes.category.NOT_CARRIER": "Not a carrier by copies",
    "genes.category.CARRIER": "Carrier",
    "genes.category.AFFECTED": "Disease",
    "genes.category.PREDISPOSITION": "Cancer predisposition",
    "genes.category.RISK_RAISED": "Higher risk of being a carrier",
    "genes.category.NO_RESULT": "No result",
    "genes.category.UNSETTLED": "Needs clarification",
    "genes.category.EXTRA_COPY": "Extra gene copy",
    "genes.class": "Class",
    "genes.why": "Why is the class changed?",
    "genes.save": "Save class",
    "genes.classHelp": "These are known changes, so no criteria are counted. The proposed class comes from the source below; you decide.",
    "genes.add": "Add a result for SMN1, alpha-globin, CYP21A2, GBA1 or PMS2",
    "genes.addHelp": "These genes need a special caller or a laboratory method. Files: DRAGEN targeted.json, SMNCopyNumberCaller, Gauchian, Paraphase. Or type in the result, for example of MLPA.",
    "genes.way": "How?",
    "genes.wayFile": "File of a caller",
    "genes.wayForm": "Type in",
    "genes.file": "File",
    "genes.unknown": "No result",
    "genes.smn1": "SMN1 copies (exon 7)",
    "genes.smn2": "SMN2 copies (exon 7)",
    "genes.marker": "Marker of a silent carrier (c.*3+80T>G, c.*211_*212del)",
    "genes.notExamined": "Not examined",
    "genes.notFound": "Not found",
    "genes.found": "Found",
    "genes.modifier": "SMN2 copies with c.859G>C",
    "genes.first": "Alpha-globin, first chromosome",
    "genes.second": "Alpha-globin, second chromosome",
    "genes.examined": "Non-deletional variants were examined",
    "genes.variant": "Variant of HBA1 or HBA2",
    "genes.onCopies": "On how many copies",
    "genes.addVariant": "Add a variant",
    "genes.confirmSample": "I have checked that this file belongs to this patient",
    "genes.start": "Add and interpret",
    "policies.genes": "Duplicated gene interpretation",
    "policies.genesHelp": "SMN1, alpha-globin, CYP21A2, GBA1, PMS2. Off until your laboratory has compared its caller or method with samples of known result.",
    "mito.kind": "Mitochondrial DNA",
    "mito.kindHelp": "Reads the chrM calls of the file with their level. Sources: gnomAD mitochondrial variants and ClinVar.",
    "mito.facts": "Mitochondrial variant",
    "mito.level": "Level of heteroplasmy",
    "mito.depth": "depth",
    "mito.effect": "Effect",
    "mito.population": "gnomAD",
    "mito.populationText": "{a} of {n} people in nearly all copies, {b} in a part of the copies",
    "mito.levelHelp": "The level can differ between tissues. In blood it can be lower than in muscle or urine and fall with age.",
    "mito.criteria": "Criteria for mitochondrial DNA (ACMG/AMP 2020)",
    "mito.class": "Class from the criteria",
    "mito.conflict": "Criteria for and against stand side by side. The class stays uncertain until you settle it.",
    "mito.strength": "Strength",
    "mito.none": "No criterion yet",
    "mito.why": "Why are the criteria changed?",
    "mito.save": "Save criteria",
    "mito.manual": "SIRALOOM proposes only frequency, new stops, shifts of the frame, changes of length and silent changes. Enter patients, family, functional studies and predictors yourself.",
    "mito.calls": "Mitochondrial calls",
    "mito.limit": "Lowest level assessed, except for disease variants known to ClinVar:",
    "mito.decision.CANDIDATE": "Needs a decision",
    "mito.decision.COMMON": "Common in the population",
    "mito.decision.NO_GENE": "Outside the genes",
    "mito.decision.SYNONYMOUS": "Protein unchanged",
    "mito.decision.LOW_LEVEL": "Below the lowest level",
    "mito.decision.FILTERED_BY_THE_CALLER": "Marked as doubtful by the caller",
    "policies.mito": "Mitochondrial interpretation",
    "policies.mitoHelp": "Off until your laboratory has validated it with its own caller and samples with known results, for each tissue you test.",
    "policies.mitoLevel": "Lowest validated level",
    "dataSources.use.gnomad_mt": "How often mitochondrial variants occur. Needed for mitochondrial DNA.",
    "combined.title": "Small variant and copy-number change in the same gene",
    "combined.small": "Small variant",
    "combined.aside": "considered, not reported",
    "combined.all": "Show all",
    "combined.help": "Compared with the newest finished analysis of the other kind. This changes no class. Changes classed as benign are left out.",
    "combined.phaseHelp": "To know whether they are on different copies, enter the genotypes of the parents for both variants (step 1, family). For the copy-number change enter 0/1 or 0/0 yourself.",
    "combined.pm3": "The other copy carries a change classed as disease-causing. For a recessive disease, look at PM3 for the small variant.",
    "combined.half": "This report would show only one side of these pairs. Include the other analysis, or make sure that the other side is rightly left out.",
    "combined.inside": "{h} of {n} well-read small variants inside this loss are heterozygous.",
    "combined.insideNone": "No well-read small variant lies inside this loss, so the small variants cannot confirm it.",
    "combined.insideAgainst": "With one copy left there should be none: this speaks against the loss, or for a mosaic change. Check the reads.",
    "reports.joined": "Include in the same report",
    "reports.joinedHelp": "Each analysis must be reviewed and ready by itself.",
    "policies.cnv": "Copy-number interpretation",
    "policies.cnvHelp": "Off until your laboratory has validated it with its own caller and samples with known results. No concordance study by SIRALOOM exists yet.",
    "policies.cnvState": "State",
    "policies.cnvOff": "Off",
    "policies.cnvOn": "On",
    "policies.cnvValidation": "Where is your validation documented?",
    "policies.approveCnv": "Approve",
    "dataSources.use.mane": "Protein-coding genes with one agreed transcript each. Needed for copy-number variants.",
    "dataSources.use.clingen_dosage": "Genes and regions for which a missing or an additional copy is known to cause disease. Needed for copy-number variants.",
    "dataSources.use.gnomad_sv": "How often losses and gains occur in the population. Without it common copy-number variants stay in the list.",
    "workspace.profileWes38": "Standard WES · GRCh38",
    "workspace.profileWgs38": "Standard WGS · GRCh38",
    "workspace.profileWes37": "Standard WES · GRCh37",
    "workspace.files": "Case files",
    "workspace.filesLead": "The files you gave and the files SIRALOOM made.",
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
    "resources.globalDiscoveryNotice": "Centrally discovered release; register a laboratory version to use it.",
    "resources.prepareStaging": "Prepare and check storage",
    "resources.executeStaging": "Download and verify",
    "resources.stagingRecords": "Staging attempts",
    "resources.sourceUrl": "Source URL or lab-mounted file path",
    "resources.expectedSize": "Expected size (bytes)",
    "resources.expectedSha256": "Expected SHA-256",
    "resources.storageAvailable": "Free storage",
    "resources.storageRequired": "Required storage",
    "resources.allowedHosts": "Approved publisher hosts",
    "resources.localSourceRoots": "Lab-mounted source folders",
    "resources.localStagingDisabled": "Local staging disabled: no lab-mounted source folders are configured.",
    "resources.remoteStagingDisabled": "Remote staging disabled: no approved publisher hosts.",
    "resources.noStagingRecords": "No staging attempts for this resource version.",
    "resources.stagingQueued": "Staging queued.",
    "resources.stagingRunning": "Staging is running",
    "resources.stagingCompleted": "Staging and integrity verification completed",
    "resources.stagingBlocked": "Staging is blocked. Review the preflight or integrity error.",
    "resources.stagingError": "Staging error",
    "resources.resourceCacheRoot": "Resource cache",
    "resources.retryStaging": "Retry staging",
    "resources.stagingPolicy": "Remote staging: approved public HTTPS releases only.",
    "resources.observedSize": "Observed size",
    "resources.observedSha256": "Observed SHA-256",
    "workspace.capacityPreflight": "Check of the free disk space",
    "workspace.capacityEstimate": "Estimated capacity needed",
    "workspace.capacityNotConfigured": "The check of the free disk space is off.",
    "workspace.capacityReservationNotProvided": "Estimate only; space is not reserved.",
    "workspace.availableStorage": "Available",
    "workspace.totalStorage": "Total",
    "workspace.storageCapacityIssue": "Capacity issue",
    "resources.storageCapacity": "Deployment storage capacity",
    "resources.uploadLimit": "Configured upload limit",
    "resources.capacityPreflightEnabled": "Disk space is checked before each analysis",
    "resources.capacityPreflightDisabled": "Disk space is not checked before an analysis",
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
    "review.inheritanceRecorded": "تم تسجيل تقييم الوراثة. لم تُحدَّد قوة ACMG.",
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
    "cases.validationUploadHelp": "يتم التحقق مقابل الملف المرفوع.",
    "cases.supportedFiles": "المدعوم:",
    "cases.originalArtifact": "يُحفظ الملف الأصلي دون تغيير.",
    "cases.indexPairing": "الاقتران المتوقع:",
    "cases.indexExtension": ".tbi أو .csi",
    "cases.readyCheckHelp": "راجع الحالة قبل التحليل.",
    "cases.readyDetailText": "تم التحقق من ملف VCF الأساسي وتأكيد إصدار الجينوم.",
    "cases.invalidPrimaryText": "فشل التحقق من ملف VCF الأساسي.",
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
    "reports.messageEvaluate": "تم تقييم قابلية الإبلاغ. القرارات النهائية تتطلب مراجعة معتمدة.",
    "reports.messageReason": "سبب مراجعة قابلية الإبلاغ مطلوب.",
    "reports.messageFinalized": "تم اعتماد قرار قابلية الإبلاغ وتسجيله في سجل التدقيق.",
    "reports.messageGenerate": "أُنشئت المسودة. افتح ملف PDF وراجعه ثم وقّعه أدناه.",
    "reports.messageFinalize": "تم تسجيل الاعتماد. يحل التقرير النهائي الجديد محل النسخة السابقة.",
    "reports.messageSignoutReason": "استخدم حقل سبب المراجعة لتوقيع التقرير.",
    "reports.messageErrorEvaluate": "تعذر تقييم قابلية الإبلاغ.",
    "reports.messageErrorGenerate": "تعذر إنشاء التقرير.",
    "reports.messageErrorFinalize": "فشل اعتماد التقرير النهائي.",
    "reports.messageRefreshFailed": "اكتمل الإجراء؛ تعذر تحديث الحالة.",
    "cases.refresh": "تحديث",
    "cases.orgHelp": "تُنشأ ضمن مؤسستك.",
    "cases.specimenHelp": "سجّل العينة الخاصة بملف VCF هذا.",
    "cases.uploadHelp": "VCF · VCF.GZ · VCF.BGZ",
    "cases.validationHelp": "يتم التحقق مقابل الملف المرفوع.",
    "cases.indexHelp": "فهرس TBI أو CSI اختياري لملف VCF الأساسي.",
    "cases.continue": "متابعة",
    "cases.continueIndex": "المتابعة إلى الفهرس",
    "cases.skipIndex": "تخطي الفهرس والمراجعة",
    "cases.openWorkspace": "فتح التحليل",
    "cases.openDossier": "فتح ملف الحالة",
    "cases.dossierTitle": "ملف الحالة",
    "cases.dossierNotFound": "تعذر تحميل هذه الحالة.",
    "cases.dossierNoSpecimens": "لم تُسجّل عينات لهذه الحالة.",
    "cases.dossierNoFiles": "لا توجد ملفات محفوظة لهذه الحالة حتى الآن.",
    "cases.dossierNoAnalyses": "لم تُنشأ تحليلات لهذه الحالة.",
    "cases.dossierStartFromWorkspace": "تابع الإعداد في مساحة العمل.",
    "cases.dossierNoReports": "لا تتوفر تقارير لهذه الحالة حتى الآن.",
    "cases.dossierReportsLead": "التقارير حسب التحليل والنسخة مع البصمات الموقّعة.",
    "cases.dossierSignedHash": "بصمة SHA-256 للتقرير الموقّع",
    "cases.dossierOpenReports": "فتح سير عمل التقرير",
    "cases.dossierProvenanceNote": "سجل الأحداث الكامل متاح في التدقيق.",
    "cases.dossierReportsUnavailable": "تعذر تحميل سجلات التقارير",
    "cases.dossierLargeDownloadRequiresStreaming": "الملفات الأكبر من 512 ميغابايت تتطلب متصفحاً يدعم الحفظ المباشر على القرص.",
    "cases.dossierDownloadComplete": "اكتمل التنزيل.",
    "workspace.updatedAt": "آخر تحديث",
    "workspace.downloading": "جارٍ تجهيز التنزيل…",
    "cases.readyHelp": "راجع الحالة قبل التحليل.",
    "cases.readyDetail": "تم التحقق من ملف VCF الأساسي وتأكيد إصدار الجينوم.",
    "cases.invalidPrimary": "فشل التحقق من ملف VCF الأساسي.",
    "cases.chooseVcf": "اختر ملف VCF / VCF.GZ / VCF.BGZ",
    "cases.chooseIndex": "اختر ‎.tbi أو ‎.csi",
    "cases.expectedPairing": "الاقتران المتوقع: ",
    "cases.validationPassed": "تم التحقق من ملف VCF الأساسي وتأكيد إصدار الجينوم.",
    "cases.eyebrow": "إدخال الحالة",
    "cases.title": "الحالات",
    "cases.lead": "استقبال الحالة والعينة وملف VCF.",
    "cases.back": "العودة إلى لوحة المعلومات",
    "cases.registry": "سجل الحالات",
    "cases.existing": "الحالات الحالية",
    "cases.registryHelp": "اختر حالة للمتابعة.",
    "cases.none": "لم يتم العثور على حالات",
    "cases.createHelp": "تُحفظ الحالات ضمن مؤسستك.",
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
    "cases.addSpecimen": "تسجيل عيّنة أخرى (مثل أحد الوالدين في الثلاثي)",
    "cases.typeUnspecified": "النوع غير محدد",
    "cases.upload": "رفع مجموعة بيانات المتغيرات",
    "cases.reference": "الجينوم المرجعي",
    "cases.index": "إضافة ملف الفهرس (.tbi أو .csi)",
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
    "cases.build": "إصدار الجينوم",
    "cases.primaryValidation": "التحقق الأساسي",
    "cases.indexLabel": "الفهرس",
    "cases.validatedSuccessfully": "تم التحقق بنجاح.",
    "cases.validationWarnings": "تحذيرات",
    "cases.sourceOnlyFormatFields": "حقول FORMAT المحفوظة في المصدر فقط",
    "cases.sourceOnlyFormatFieldsPolicy": "محفوظة في ملف VCF المصدر؛ لا تُنقل إلى السجلات المُطبّعة.",
    "cases.failedValidation": "تم تخزينه لكن فشل التحقق منه.",
    "reports.eyebrow": "إصدار التقارير المحكوم",
    "reports.title": "التقارير والاعتماد النهائي",
    "reports.lead": "قابلية الإبلاغ والتقارير ذات النسخ والاعتماد.",
    "reports.analysisId": "معرّف التحليل",
    "reports.type": "نوع التقرير",
    "reports.clinical": "التفسير السريري",
    "reports.analytical": "تحليل كامل",
    "reports.evaluate": "تقييم قابلية الإبلاغ",
    "reports.generate": "إنشاء مسودة",
    "reports.section": "قابلية الإبلاغ",
    "reports.none": "لا توجد قرارات لقابلية الإبلاغ",
    "reports.help": "قيّم التحليل لإنشاء مقترحات قابلية الإبلاغ.",
    "reports.human": "المراجعة البشرية لقابلية الإبلاغ",
    "reports.noSelected": "لم يتم تحديد قرار",
    "reports.selectHelp": "اختر سجل قابلية إبلاغ.",
    "reports.variant": "المتغير",
    "reports.disposition": "التصرف النهائي",
    "reports.reviewVersion": "إصدار المراجعة",
    "reports.policy": "مبررات السياسة",
    "reports.finalDisposition": "التصرف النهائي",
    "reports.rationale": "مبررات المراجع",
    "reports.finalize": "اعتماد قابلية الإبلاغ نهائيًا",
    "reports.versions": "إصدارات التقرير",
    "reports.lineage": "المسودات والتقارير الموقعة",
    "reports.noReports": "لم يتم إنشاء تقارير",
    "reports.reportHelp": "أنشئ مسودة سريرية أو تحليلية.",
    "reports.pdf": "PDF",
    "reports.signout": "اعتماد / اعتماد نهائي",
    "reports.authorizationChecking": "جارٍ التحقق من صلاحيات المختبر…",
    "reports.authorizationUnavailable": "تعذر تأكيد صلاحياتك. إجراءات التقرير غير متاحة.",
    "reports.writeRoleHelp": "يتطلب صلاحية الكتابة على الحالة.",
    "reports.signoutRoleHelp": "يتطلب دور المعتمِد في المختبر.",
    "audit.eyebrow": "الحوكمة · التدقيق",
    "audit.title": "التدقيق وسلسلة المصدر",
    "audit.lead": "سجل الحالة: سير العمل والأدلة والمراجعة والتقارير والمصدر.",
    "audit.open": "فتح مساحة العمل",
    "audit.history": "سجل الحالات",
    "audit.refresh": "تحديث",
    "audit.none": "لا توجد حالات",
    "audit.help": "أنشئ حالة أو حمّلها من صفحة الحالات.",
    "audit.openCases": "فتح الحالات",
    "audit.timeline": "الخط الزمني",
    "audit.eventsNone": "لا توجد أحداث تدقيق",
    "audit.selectHelp": "اختر حالة لها نشاط مسجل.",
    "review.eyebrow": "المراجعة السريرية",
    "review.title": "مساحة التفسير السريري",
    "review.lead": "النمط الظاهري والعائلة والأدلة والتصنيف وقابلية الإبلاغ لكل متغير.",
    "review.open": "فتح مساحة المتغيرات",
    "review.analysisId": "معرّف التحليل",
    "review.status": "حالة المراجعة",
    "review.classification": "التصنيف",
    "review.reportability": "قابلية الإبلاغ",
    "review.refresh": "تحديث قائمة المراجعة السريرية",
    "review.queue": "قائمة المراجعة السريرية",
    "review.awaiting": "بانتظار تصنيفك",
    "review.awaitingHelp": "لم يُسجَّل تصنيف لهذه المتغيرات لأن القرار يحتاج إلى شخص. التصنيف المعروض هو ما تشير إليه المعايير حتى الآن ولا يُحفظ.",
    "review.suggested": "مقترح",
    "review.suggestedNone": "لا يمكن الجمع آلياً",
    "review.awaitingMore": "تُعرض الأقوى فقط. البقية في تبويب المتغيرات.",
    "review.adviceFailed": "تعذر على SIRALOOM حساب كل اقتراحاته لهذا المتغير. قد ينقص شيء هنا؛ قرر من دونها وأخبر المسؤول لديكم.",
    "review.othersFailed": "تعذر البحث عن مرضى آخرين لديهم هذا المتغير. ابحث عنهم بنفسك وأخبر المسؤول لديكم.",
    "draft.unclear": "النمط الجيني للمريض عند المتغير {v} غير واضح.",
    "draft.frequencyAll": "تكراره في gnomAD هو {f}.",
    "draft.gnomadWarns": "يذكره gnomAD لكنه ينبّه إلى جودة هذا الموضع، لذا فإن تكراره غير مؤكد.",
    "draft.notRead": "لم يقرأ gnomAD هذا الموضع جيدًا، لذا فإن تكراره غير معروف.",
    "draft.button": "اكتب مسودة",
    "draft.help": "يكتب الحقائق المحفوظة بلغة هذه الصفحة. اقرأها وصححها وأضف استنتاجك.",
    "draft.replace": "هل تريد استبدال النص الذي كتبته بمسودة؟",
    "draft.oneCopy": "لدى المريض نسخة واحدة من المتغير {v}.",
    "draft.twoCopies": "لدى المريض نسختان من المتغير {v}.",
    "draft.variant": "وُجد المتغير {v}.",
    "draft.effect": "التأثير: {e}.",
    "draft.frequency": "أعلى تكرار له في مجموعة سكانية من gnomAD هو {f}.",
    "draft.absent": "لم يوجد في gnomAD.",
    "draft.notListed": "غير مدرج في gnomAD.",
    "draft.clinvar": "يذكره ClinVar بتصنيف: {c} ({s}).",
    "draft.mother": "انتقل من الأم.",
    "draft.father": "انتقل من الأب.",
    "draft.both": "يوجد لدى كلا الوالدين.",
    "draft.newConfirmed": "لم يوجد لدى أي من الوالدين، والأنماط الجينية للعائلة تتوافق مع الوالدين (طفرة جديدة).",
    "draft.newOpen": "لم يوجد لدى أي من الوالدين؛ ولم يتأكد الوالدان بعد.",
    "draft.motherOnly": "يوجد لدى الأم؛ ولم يُفحص الأب.",
    "draft.fatherOnly": "يوجد لدى الأب؛ ولم تُفحص الأم.",
    "draft.scores": "درجات التنبؤ: {s}.",
    "draft.disease": "يصنف ClinGen الصلة بين {g} و{d}: {c}.",
    "draft.findings": "علامات المريض المدرجة لمرض {d}: ‏{n} من {m} ({l}).",
    "draft.criteria": "معايير ACMG/AMP: ‏{l}.",
    "draft.class": "التصنيف: {c}.",
    "review.othersTold": "أصبحت {n} حالة منتهية لمرضى آخرين لديهم هذا المتغير في صندوق إعادة التحليل.",
    "reanalysis.change.LAB_CLASS": "تصنيف جديد في مختبركم",
    "agreement.title": "كم مرة وافقتم SIRALOOM؟",
    "agreement.lead": "محسوب من التصنيفات التي اعتمدها مختبركم. أرقام فقط، بلا مرضى.",
    "agreement.show": "اعرض أرقامنا",
    "agreement.none": "لم يُعتمد أي تصنيف بعد.",
    "agreement.counted": "{v} متغيرًا معتمدًا في {c} حالة. تصنيفكم مقارنة بتصنيف المعايير الآلية وحدها:",
    "agreement.criterion": "المعيار",
    "agreement.share": "الموافقة",
    "agreement.same": "مقبول",
    "agreement.other_strength": "قوة أخرى",
    "agreement.rejected": "مرفوض",
    "agreement.not_looked_at": "لم يُنظر فيه",
    "agreement.added": "أضفتموه",
    "agreement.help": "«الموافقة» هي نسبة الاقتراحات المقبولة من بين ما قرره شخص. و«لم يُنظر فيه» هي اقتراحات لم يقبلها أو يرفضها أحد قبل اعتماد التصنيف. والعدد القليل من المتغيرات لا يدل على الكثير.",
    "known.title": "اختبار بمرضى معروفين",
    "reanalysis.moreChanges": "{n} تغييرات أخرى",
    "reanalysis.change.NOW_DISEASE_CAUSING": "أصبح ClinVar يذكره كممرض",
    "reanalysis.change.NO_LONGER_DISEASE_CAUSING": "لم يعد ClinVar يذكره كممرض",
    "reanalysis.change.MORE_COMMON": "أكثر شيوعًا مما كان يُظن",
    "reanalysis.change.RARE_NOW": "أندر مما كان يُظن",
    "reanalysis.change.EFFECT": "تأثير مختلف على الجين",
    "reanalysis.change.SCORE": "تغيرت درجة التنبؤ",
    "reanalysis.change.NAME": "اسم مختلف للمتغير",
    "reanalysis.change.GENE_DISEASE": "ClinGen: الصلة بين الجين والمرض",
    "reanalysis.change.NEW_DISEASE": "OMIM: مرض جديد لهذا الجين",
    "reanalysis.change.HGMD": "تصنيف HGMD",
    "reanalysis.change.FINDING_FITS": "علامة لدى المريض أصبحت مدرجة لمرض",
    "reanalysis.change.TERM": "تغير مصطلح إحدى العلامات",
    "review.secondFault": "قد يكون هناك خلل ثانٍ مخفي",
    "review.nextTitle": "ما الذي قد يغير التصنيف",
    "review.nextPoints": "النقاط الناقصة للوصول إلى «{c}»: {n} (مقياس النقاط).",
    "review.nextAccept": "مع {k} يصبح التصنيف «{c}».",
    "review.nextParents": "افحص الوالدين: إذا لم يوجد المتغير لدى أي منهما وتأكدت أبوتهما، فقد يصبح التصنيف «{c}».",
    "review.nextHelp": "محسوب بقواعد هذه الحالة. اقبل المعيار فقط إذا كان صحيحًا، لا للوصول إلى تصنيف معين.",
    "review.clinvarDiffers": "يذكر ClinVar «{a}» ({s}). وتصنيفك هو «{b}». راجع الأدلة واكتب السبب.",
    "review.clinvarDiffersAsk": "تصنيفك يختلف عن ClinVar. هل كتبت السبب وتريد الاعتماد؟",
    "reanalysis.changedOf": "غيّرت البيانات الجديدة شيئًا في {n} من {m} حالة تمت مقارنتها.",
    "reanalysis.changedHelp": "تمت مقارنة كل المصادر ما عدا المرجع الجينومي الجديد والقواعد الجديدة، فهي تخص كل الحالات المدرجة لها. ولا تُقارن المتغيرات التي تشير إلى أنها حميدة، لذا تبقى تغييرات صغيرة ممكنة في الحالات الأخرى.",
    "reanalysis.onlyChanged": "اعرض هذه الحالات فقط",
    "reanalysis.noneChanged": "تمت المقارنة: لم يتغير شيء مهم لهذا المريض.",
    "nav.knownPatients": "فحص SIRALOOM",
    "known.kicker": "التحقق",
    "known.lead": "أدخل حالات تعرفون نتيجتها مسبقًا. يبيّن SIRALOOM هل يجد النتيجة نفسها. لا يُغيَّر شيء ولا يُحفظ؛ نزّل النتيجة لسجلاتكم.",
    "known.list": "سطر لكل نتيجة: الحالة؛ المتغير؛ التصنيف",
    "known.listHelp": "المتغير: الجين والتغير (ASXL1 c.1210C>T) أو الموضع في GRCh38 ‏(20-32433408-C-T). التصنيف: P أو LP أو VUS أو LB أو B، أو NEGATIVE لحالة بلا نتيجة.",
    "known.file": "افتح ملفًا (CSV)",
    "known.compare": "قارن",
    "known.wrongLines": "يلزم ثلاثة أجزاء: الحالة؛ المتغير؛ التصنيف. راجع هذه الأسطر:",
    "known.summary": "النتيجة",
    "known.foundOf": "المتغيرات المعروفة التي وُجدت",
    "known.sameSide": "المعنى نفسه",
    "known.meaning": "التصنيف تحت «SIRALOOM» يأتي من المعايير الآلية وحدها، قبل أي قرار من شخص. و«غير محدد» شائع هنا لأن أدلة العائلة والأدبيات والتجارب تحتاج إلى شخص.",
    "known.case": "الحالة",
    "known.variant": "المتغير",
    "known.expected": "التصنيف المعروف",
    "known.result": "النتيجة",
    "known.place": "الترتيب في القائمة",
    "known.approved": "التصنيف المعتمد",
    "known.agreement": "التوافق",
    "known.download": "تنزيل (CSV)",
    "known.print": "اطبع أو احفظ بصيغة PDF",
    "known.agree.SAME": "التصنيف نفسه",
    "known.agree.SAME_SIDE": "المعنى نفسه",
    "known.agree.DIFFERENT": "مختلف",
    "known.agree.OPPOSITE": "معاكس",
    "known.status.FOUND": "وُجد",
    "known.status.FOUND_NOT_A_CANDIDATE": "في الملف، لكنه لم يُختر للمراجعة",
    "known.status.NOT_FOUND": "لم يوجد",
    "known.status.SEVERAL_FOUND": "يناسبه أكثر من متغير؛ اذكر الموضع",
    "known.status.CASE_NOT_FOUND": "هذه الحالة غير موجودة",
    "known.status.NOT_ANALYZED": "لا يوجد تحليل منتهٍ",
    "known.status.CLASS_NOT_UNDERSTOOD": "التصنيف غير مفهوم",
    "known.status.VARIANT_NOT_UNDERSTOOD": "المتغير غير مفهوم",
    "known.status.NEGATIVE": "متغيرات ممرضة وُجدت",
    "review.twoCopies": "أشخاص لديهم نسختان",
    "review.suggestTitle": "ما الذي تقوله بياناتكم",
    "review.suggestHelp": "قرأ SIRALOOM ذلك من بياناتكم. ولا يُحتسب إلا بعد أن تقبله عند المعيار أدناه.",
    "review.suggestNoStrength": "القرار لك",
    "review.suggestCheck": "تحقق أولًا",
    "review.suggestUse": "املأ عند {c}",
    "review.suggestFilled": "تم الملء أدناه. اقرأه واضغط قبول عند {c}.",
    "license.trial": "تجربة مجانية، ليست للمرضى:",
    "get.custom": "خطة مخصصة: عدد الحسابات والتحاليل والأشهر الذي تختارونه",
    "get.wish": "ماذا تحتاجون؟",
    "get.wishExample": "مثلًا 3 حسابات، 20 تحليلًا في الشهر، 4 أشهر",
    "terms.title": "اتفاقية الترخيص",
    "terms.acceptLaboratory": "قرأت اتفاقية الترخيص وسياسة الخصوصية. ولي صلاحية قبولهما نيابة عن مختبري، وأقبلهما.",
    "terms.accept": "قرأت اتفاقية الترخيص وسياسة الخصوصية وأقبلهما.",
    "terms.openPage": "افتح الاتفاقية في صفحة مستقلة",
    "terms.privacy": "سياسة الخصوصية",
    "get.title": "احصل على SIRALOOM",
    "get.lead": "اقرأ الاتفاقية واقبلها. بعدها يُفتح برنامج البريد لديك برسالة جاهزة. وبعد أن نستلمها نرسل إليك رابط التنزيل.",
    "get.plan": "الخطة",
    "get.trial": "تجربة مجانية: 7 أيام، 10 تحاليل",
    "get.send": "اقبل وأرسل الطلب",
    "get.copy": "إذا لم تُفتح نافذة البريد فانسخ هذا النص في رسالة إلى",
    "license.usage": "رخصتكم",
    "license.users": "حسابات الموظفين: {used} من {limit}",
    "license.analyses": "التحاليل: {used} من {limit}، حتى {date}",
    "audit.downloadList": "تنزيل هذا السجل (Excel، CSV)",
    "audit.downloadAll": "كل ما يخص الحالة مع المصدر (ZIP)",
    "audit.csvTime": "الوقت (UTC)",
    "audit.csvWhat": "الحدث",
    "audit.csvWho": "من",
    "audit.csvReason": "السبب",
    "audit.csvBefore": "قبل",
    "audit.csvAfter": "بعد",
    "audit.csvVersion": "إصدار البرنامج",
    "workspace.findInPubmed": "ابحث في PubMed (يفتح تبويبًا جديدًا)",
    "review.onlyReviewer": "يسجل هذا أخصائي الوراثة أو المراجع أو مدير المختبر فقط.",
    "caseTabs.someone": "شخص آخر",
    "caseTabs.otherChanged": "غيّر هذه الحالة أثناء فتح الصفحة",
    "caseTabs.otherChangedHelp": "احفظ نصك أولًا ثم اعرض الحالة الجديدة.",
    "caseTabs.showNow": "عرض الحالة الجديدة",
    "role.readOnly": "يمكنك قراءة هذا. دورك لا يسمح بتغييره: اطلب ذلك من مدير المختبر أو أخصائي الوراثة أو المعلوماتية الحيوية أو العالِم.",
    "role.eraseOnly": "مدير المختبر أو المسؤول الإداري فقط يمكنه محو حالة ورؤية هذه القائمة.",
    "panels.badFile": "تعذرت قراءة هذا الملف. اختر ملف JSON الذي حفظته من PanelApp.",
    "storage.oldReading": "لا يمكن قياس المساحة الآن. هذه آخر الأرقام التي قُرئت.",
    "storage.usedShare": "مستخدم",
    "storage.freeOf": "متاح من",
    "storage.almostFull": "هذا القرص شبه ممتلئ. حرّروا مساحة أو أضيفوا قرصًا أكبر.",
    "storage.sameDisk": "هذه المجلدات على قرص واحد وتتشارك مساحته.",
    "storage.yourFiles": "ملفات المرضى والنتائج المحفوظة في SIRALOOM",
    "storage.measured": "قيست على خادمكم في",
    "storage.renewed": "تتجدد الأرقام تلقائيًا كل 10 ثوانٍ.",
    "settings.fileNotRead": "هذا الملف ليس القائمة المذكورة هنا، لذلك لم يتغير شيء. اختر الملف الموصوف بجانب الزر.",
    "review.needsGenotypes": "سجّل أولًا النمط الجيني لفرد واحد على الأقل من العائلة أعلاه.",
    "review.saveText": "حفظ النص",
    "review.saveTextHelp": "يحفظ الحالة والتفسير والتوصية مع هذا المتغير، فيجدها هنا الزميل الذي يعتمد التصنيف.",
    "review.textSaved": "حُفظ النص. يُطبع بعد اعتماد التصنيف.",
    "quality.coverageFormat": "تعذرت قراءة هذا الملف (السطر {n}). يحتاج كل سطر إلى جين، ونسبة قواعده ذات القراءات الكافية بالمئة (من 0 إلى 100)، واختياريًا متوسط العمق، مفصولة بعلامة جدولة أو فواصل. لم يُسجل شيء.",
    "dataSources.nothingNewerSoFar": "لم يُعثر على ما هو أحدث، لكن ناشرًا واحدًا على الأقل لم يُجب. حاول لاحقًا.",
    "dataSources.ownPopulation": "تكرارات السكان الخاصة بك",
    "dataSources.noVersion": "الإصدار غير مذكور في الملف",
    "dataSources.stopUsing": "إيقاف الاستخدام",
    "dataSources.stopHelp": "لن تستخدمه التحليلات الجديدة بعد الآن. وتبقى النتائج والتقارير السابقة. السبب (10 أحرف على الأقل، مثال: انتهت الرخصة):",
    "review.calculatedUsed": "مُلئت القوة والسبب عند هذا المعيار أدناه. راجع الأدلة المرتبطة ثم اضغط «قبول».",
    "dataSources.note.DAILY": "تُكتب هذه القائمة من جديد كل يوم. يذكّرك SIRALOOM مرة كل شهر؛ ولأخذها قبل ذلك اضغط «تثبيت إصدار جديد».",
    "dataSources.newestInUse": "أحدث إصدار لدى الناشر مستخدم أو موجود على هذا الخادم:",
    "dataSources.newestIs": "أحدث إصدار لدى الناشر هو",
    "dataSources.note.FIXED": "تسلسل الجينوم هذا ثابت ولا تصدر له إصدارات جديدة.",
    "dataSources.note.RULES_PAGE": "يُبحث عن مجموعات القواعد الجديدة وتُعتمد في الصفحة:",
    "dataSources.note.OWN_FILE": "يُنشئ مختبرك هذا الملف. انسخ ملفًا أحدث إلى المجلد ثم ثبّته.",
    "dataSources.note.LICENSED_PUBLISHER": "لا يرى الإصدارات الجديدة ولا ينزّلها إلا أصحاب الرخص. سجّل الدخول لدى الناشر وانسخ الملف إلى المجلد ثم ثبّته.",
    "dataSources.note.SAME_FREQUENCIES": "تكراراته السكانية هي نفسها في الإصدار 4.1، فلا حاجة إلى تثبيت شيء.",
    "dataSources.note.NEEDS_SIRALOOM_UPDATE": "يمكن تثبيته بعد تحديث SIRALOOM بنسخة تستطيع قراءته. وحتى ذلك الحين يبقى الإصدار المستخدم صالحًا.",
    "dataSources.use.lab_population": "كم مرة يُرى المتغير لدى أشخاص من منطقتك أو مختبرك. يُعرض بجانب gnomAD.",
    "dataSources.ownFile": "ملف يُنشئه مختبرك:",
    "dataSources.scoresTitle": "درجات التنبؤ",
    "dataSources.scoresHelp": "برامج تقدّر ما إذا كان المتغير يضر البروتين أو التضفير. تُقرأ مع VEP. انسخ الملفات إلى المجلد أعلاه وحدد الدرجة وأدخل الرخصة حيث يلزم.",
    "dataSources.score.AlphaMissense": "ضرر تغيّر الحمض الأميني.",
    "dataSources.score.REVEL": "ضرر تغيّر الحمض الأميني. مجاني للاستخدام غير التجاري؛ ويحتاج المختبر التجاري إلى إذن.",
    "dataSources.score.SpliceAI": "تغيّر التضفير. يحتاج الاستخدام التجاري إلى رخصة من Illumina.",
    "dataSources.score.CADD": "الضرر العام لأي متغير. يحتاج الاستخدام التجاري إلى رخصة من جامعة واشنطن.",
    "dataSources.useScore": "استخدام",
    "dataSources.problem.NOT_FOUND": "لا يوجد ملف في المجلد بعد. الملفات المطلوبة:",
    "dataSources.scoreDownload": "لا يوجد ملف في المجلد بعد. ينزّله SIRALOOM من الناشر (0.6 غيغابايت) عند تحديده.",
    "dataSources.publisherPage": "صفحة الناشر",
    "dataSources.scoresNeedVep": "ثبّت Ensembl VEP أولًا.",
    "dataSources.scoresRunning": "يجري تثبيت VEP أو ينتظر الاعتماد. يمكن تغيير الدرجات بعد ذلك.",
    "dataSources.scoresApply": "فحص هذه الدرجات وتجهيزها",
    "dataSources.scoresApplyHelp": "يُعاد إعداد VEP بالدرجات المحددة فقط ويُختبر بمتغيرات معروفة، ثم يعتمده مدير المختبر. وتُدرج الحالات المنتهية في إعادة التحليل.",
    "license.endsSoon": "تنتهي رخصة SIRALOOM في {date}. بعد هذا اليوم لا يمكن بدء تحاليل جديدة أو إعادة تحليل حتى يُثبَّت ملف الرخصة الجديد. ويبقى كل شيء آخر متاحًا.",
    "license.ended": "انتهت رخصة SIRALOOM في {date}. لا يمكن بدء تحاليل جديدة أو إعادة تحليل حتى يُثبَّت ملف الرخصة الجديد. وتبقى الحالات والمراجعات والتقارير متاحة.",
    "review.asideAlone": "يصنّف ClinVar هذا المتغير كمسبّب للمرض. لا يمكن إغلاقه إلا منفردًا مع سبب مكتوب من 10 أحرف على الأقل، مثل: نسخة واحدة من جين متنحٍّ، حامل.",
    "reanalysis.included": "مشمول في التحليل {n} الذي لم ينتهِ بعد",
    "review.pointsDiffer": "فئة هذا المتغير هي {c}: وهي تتبع قواعد الجمع ACMG/AMP 2015. النقاط عرض ثانٍ فقط.",
    "workspace.stepProgress": "اكتمل {n}% من المتغيرات",
    "review.linkEvidenceCount": "{n} من {m} مرتبطة",
    "review.knownInClinvar": "ClinVar: ممرض (محتمل)",
    "settings.programVersion": "إصدار البرنامج",
    "review.asideListNewest": "تظهر أحدث {n}.",
    "review.asideNoDisease": "حدّد ما يقع في جينات بلا مرض معروف",
    "review.asideNoDiseaseHelp": "لا يربط HPO أي مرض بهذه الجينات. يتم تحديدها فقط؛ أغلقها مع ذكر السبب.",
    "cases.noneWhy": "ترى الحالات المسندة إليك. يسند مدير المختبر الأشخاص داخل الحالة، أو يفتح كل الحالات للموظفين: إعدادات مساحة العمل، الوصول والاعتماد.",
    "generalRules.score": "درجة التنبؤ لمعياري PP3 وBP4 (واحدة لكل الجينات)",
    "generalRules.scoreInstalled": "مثبتة",
    "generalRules.scoreMissing": "غير مثبتة: يبقى PP3 وBP4 للمراجع",
    "dataSources.askPublishers": "ابحث عن إصدارات جديدة",
    "dataSources.asking": "جارٍ سؤال الناشرين…",
    "dataSources.nothingNewer": "لا يوجد لدى الناشرين ما هو أحدث مما تستخدمه.",
    "dataSources.publishersNotReached": "لا يستطيع الخادم الوصول إلى الناشرين. بدون إنترنت انسخ الملفات الجديدة إلى مجلد المراجع.",
    "dataSources.publisherNotReached": "لم يُجب هذا الناشر. حاول لاحقًا.",
    "dataSources.newerOffered": "يتوفر إصدار جديد:",
    "dataSources.downloadNow": "تنزيل من الناشر الآن: الإصدار",
    "dataSources.step.DOWNLOADING_RELEASE": "جارٍ تنزيل الإصدار من الناشر…",
    "website.signInTitle": "سجّل الدخول في مختبرك",
    "website.signInBody": "يعمل SIRALOOM على خادم مختبرك. افتح العنوان الذي أعطاك إياه قسم تقنية المعلومات. وإذا لم يكن SIRALOOM لدى مختبرك بعد، فاطلب منا تجربة.",
    "website.askTrial": "اطلب تجربة",
    "review.ofRelative": "قريب",
    "findings.none": "لم تُسجَّل علامات سريرية لهذا المريض",
    "findings.waiting": "علامات في الطلب تنتظر القبول",
    "findings.why": "يمكنك البدء، لكن SIRALOOM لن يستطيع عندئذ تقديم الجينات الموافقة لعلامات المريض.",
    "findings.open": "تسجيل العلامات",
    "workspace.fileToAccept": "يجب أن يقبل مدير المختبر الملف أولًا، انظر أعلاه",
    "workspace.addFirstFile": "إضافة ملف المريض إلى هذه الحالة",
    "assays.otherwise": "وإلا",
    "license.licensedTo": "مرخَّص لـ",
    "license.testCopy": "نسخة اختبار، ليست للمرضى",
    "license.none": "لا يوجد ترخيص صالح: لا يمكن بدء تحاليل جديدة",
    "review.classNeedsPerson": "المعايير المقبولة لا تعطي تصنيفًا واحدًا. اختر التصنيف بنفسك واذكر السبب؛ بعد ذلك يمكن اعتماده.",
    "workspace.fileBeingMade": "يجري إعداد الملف الذي يضم جميع المتغيرات ويُحفظ عند اكتماله. يستغرق ذلك نحو دقيقة للإكسوم وساعة أو أكثر للجينوم. أبقِ هذه الصفحة مفتوحة.",
    "workspace.openReviewSteps": "فتح مراجعة هذا المتغير",
    "workspace.allCriteria": "جميع المعايير الـ28 في قائمة واحدة",
    "triage.showMore": "عرض 50 أخرى",
    "common.serverNotReached": "تعذر الوصول إلى خادم SIRALOOM. تحقق من اتصال الشبكة ثم حاول مرة أخرى.",
    "storage.title": "المساحة الحرة على خادمكم",
    "storage.noQuota": "هذا تخزين مختبركم الخاص، ولا يضع SIRALOOM حصة عليه.",
    "storage.checkOn": "قبل كل رفع وكل تحليل يتحقق فقط من وجود مساحة حرة كافية، حتى لا يمتلئ القرص أثناء العمل.",
    "storage.checkOff": "فحص المساحة الحرة قبل الرفع أو التحليل متوقف.",
    "review.steps": "خطوات المراجعة",
    "review.step.patient": "المريض والعائلة",
    "review.step.evidence": "الأدلة",
    "review.step.criteria": "المعايير والتصنيف",
    "review.step.decision": "القرار",
    "review.step.all": "الكل في صفحة واحدة",
    "review.stepBack": "رجوع",
    "review.stepNext": "التالي:",
    "review.filterList": "تصفية القائمة",
    "dataSources.installAll": "تثبيت كل الملفات الموجودة",
    "dataSources.installAllHelp": "ملفات موجودة وجاهزة للتثبيت:",
    "dataSources.approveAll": "اعتماد الكل واستخدامه",
    "dataSources.approveAllHelp": "فُحصت وتنتظر مدير المختبر. اقرأ نتائج كل فحص أدناه، ثم اعتمدها معًا:",
    "dataSources.lookAtFirst": "هذه تحتاج إلى قرار منفصل لأن الفحص ترك سؤالًا:",
    "settings.set": "حدده مختبركم",
    "settings.default": "القيمة القياسية",
    "settings.tab.people": "الأشخاص",
    "settings.tab.interpretation": "التفسير",
    "settings.tab.files": "الملفات والقراءات",
    "settings.tab.security": "الوصول والاعتماد",
    "settings.tab.reports": "التقرير",
    "settings.tab.connections": "البريد وLIMS",
    "settings.tab.about": "عن هذا التثبيت",
    "common.comma": "،",
    "workspace.fromFile": "كما في الملف",
    "workspace.fileMadeWith": "إصدار الجينوم في الملف",
    "integration.directorApproves": "يعتمد مدير المختبر هذا الجزء.",
    "review.asideChooseYourself": "{n} منها يُرجح أن يُتلف البروتين (توقف أو انزياح إطار أو موقع تضفير) أو يشترك في جين مع تغير في عدد النسخ. لا تُغلق دفعة واحدة: انظر في كل منها ثم حدده.",
    "caseTabs.stillRunning": "التحليل ما زال جاريًا. المعروض هنا غير مكتمل: قد تنقص تكرارات أو تصنيفات ClinVar أو متغيرات. لا تتخذ قرارًا بعد.",
    "caseTabs.notFinished": "لم يكتمل هذا التحليل. المعروض هنا غير مكتمل.",
    "caseTabs.nowFinished": "انتهى التحليل.",
    "caseTabs.showResults": "عرض النتائج الكاملة",
    "casePanels.title": "لوحات الجينات لهذه الحالة (اختياري)",
    "casePanels.help": "مع لوحة تُفسَّر جيناتها فقط، وبدونها تُفسَّر جميع الجينات.",
    "casePanels.none": "لا توجد لوحات بعد. أضفها في صفحة لوحات الجينات.",
    "cases.specimenSaved": "سُجلت العينة.",
    "cases.patientSpecimen": "عينة المريض",
    "cases.patientSpecimenHelp": "الشخص الذي يخصه التقرير. يُربط الأقارب الموجودون في الملف نفسه في تبويب العائلة.",
    "policies.directorOnly": "لا يغيّر الإعدادات التالية إلا مدير المختبر.",
    "generalRules.title": "القواعد العامة",
    "generalRules.lead": "تُستخدم هذه القواعد لكل جين ليست له قواعد من لجنة خبراء ClinGen. قرأ SIRALOOM الأرقام من المنشورات المذكورة بجانبها. قارنها بإجراء العمل المعتمد لديكم ثم اعتمدها.",
    "generalRules.notApproved": "غير معتمدة بعد",
    "generalRules.rule": "القاعدة",
    "generalRules.inUse": "المستخدم الآن",
    "generalRules.published": "يُستخدم بعد الاعتماد",
    "generalRules.source": "المصدر",
    "generalRules.atLeast": "مع ما لا يقل عن",
    "generalRules.alleles": "أليل مرصود",
    "generalRules.about.BA1": "شائع جدًا بحيث لا يسبب مرضًا نادرًا: حميد",
    "generalRules.about.PM2": "غائب أو نادر جدًا في السكان",
    "generalRules.about.PP3": "درجة التنبؤ تشير إلى ضرر (تغير حمض أميني)",
    "generalRules.about.BP4": "درجة التنبؤ تشير إلى عدم وجود أثر (تغير حمض أميني)",
    "generalRules.pm2Frequency": "أعلى تكرار (%)",
    "generalRules.pm2Alleles": "أقل عدد من الأليلات المرصودة",
    "generalRules.pm2Own": "لا يذكر ClinGen رقمًا هنا. الأرقام المعروضة اختيار شائع: استبدلها بأرقام إجراء العمل لديكم.",
    "generalRules.others": "تعمل PS1 وPM4 وPM5 دون رقم. وتستخدم PVS1 وPP2 وBP1 وBS2 وPM1 قوائم الجينات في إعدادات مساحة العمل. لا يوجد رقم عام لـ BS1، فيبقى للمراجع ما لم تُدخل رقمًا أدناه. وكل ما عدا ذلك يقرره المراجع.",
    "generalRules.approve": "اعتماد القواعد العامة",
    "generalRules.done": "اعتُمدت القواعد العامة، وتستخدمها التحاليل الجديدة.",
    "specs.allTitle": "جميع مجموعات القواعد وتغيير رقم واحد",
    "specs.from": "من",
    "specs.to": "إلى",
    "specs.addInterval": "إضافة نطاق",
    "specs.yes": "نعم",
    "nav.manual": "دليل الاستخدام",
    "reads.open": "فتح القراءات",
    "reads.title": "القراءات الخام",
    "reads.blocked": "منع المتصفح النافذة الجديدة. اسمح بالنوافذ لهذه الصفحة.",
    "reads.igv": "أُرسل إلى IGV على هذا الحاسوب. يجب أن يكون IGV مفتوحًا ومحمّلًا فيه ملف BAM أو CRAM لهذا المريض.",
    "reads.failed": "تعذّر فتح القراءات.",
    "policies.readViewer": "فتح القراءات الخام",
    "policies.readViewerDefault": "الافتراضي: برنامج IGV Desktop على حاسوب المستخدم.",
    "policies.readViewerHelp": "أدخل عنوان العارض الخاص بكم، أو عنوان IGV مع ملف المريض. يملأ SIRALOOM هذه الحقول:",
    "policies.readViewerAddress": "العنوان (فارغ: IGV Desktop)",
    "policies.approveReadViewer": "اعتماد العارض",
    "cases.movedTitle": "نُقل من GRCh37 إلى GRCh38",
    "cases.movedExplain": "أُنشئ هذا الملف بإصدار الجينوم الأقدم. نقله SIRALOOM إلى GRCh38 لأن جميع القواعد وقواعد البيانات تستخدم GRCh38. يُحتفظ بالملف الأصلي.",
    "cases.movedCount": "نُقل",
    "cases.movedReference": "مطابق لـ GRCh38، فلم يعد متغيرًا",
    "cases.movedAside": "لم يُنقل ولم يُفسَّر",
    "cases.movedUnseen": "للجينات المهمة اطلب ملف GRCh38 إن أمكن: بعض المواضع لا تُرى إلا فيه.",
    "cases.movedOriginal": "تنزيل الملف الأصلي",
    "cases.movedAsideFile": "تنزيل المتغيرات التي لم تُنقل",
    "cases.build37Help": "تُنقل ملفات GRCh37 إلى GRCh38 تلقائيًا. يستغرق ذلك بضع دقائق للجينوم.",
    "account.email": "رسائل البريد الإلكتروني",
    "account.emailHelp": "يمكن لـ SIRALOOM مراسلتك عندما يجهز تحليل أو يتوقف، أو ينتظر تقرير التوقيع، أو يحتاج أمر إلى انتباه. لا تحتوي الرسائل على بيانات المرضى: فقط عدد الرسائل المنتظرة ورابط.",
    "account.emailNotSetUp": "لم يُعدّ مختبرك البريد الإلكتروني بعد. تظهر الرسائل داخل SIRALOOM فقط.",
    "account.emailWanted": "راسلني بالبريد الإلكتروني",
    "account.emailOn": "ستصلك رسائل بريد إلكتروني.",
    "account.emailOff": "لن تصلك رسائل بريد إلكتروني بعد الآن.",
    "settings.emailTitle": "رسائل البريد الإلكتروني",
    "settings.emailState": "البريد الإلكتروني معدّ. أرسل رسالة تجريبية إلى عنوانك.",
    "settings.emailMissing": "البريد الإلكتروني غير معدّ. يملأ فريق تقنية المعلومات SMTP_HOST وMAIL_FROM في ملف إعدادات التثبيت.",
    "settings.emailTest": "أرسل إليّ رسالة تجريبية",
    "settings.emailSent": "قبل خادم البريد الرسالة التجريبية إلى",
    "nav.erasures": "محو بيانات مريض",
    "erase.kicker": "الخصوصية",
    "erase.title": "محو بيانات مريض",
    "erase.intro": "قد يطلب المريض إزالة بياناته. تزيل هذه الصفحة حالة واحدة بالكامل: العينات والملفات والتحاليل والقرارات والتقارير والرسائل. لا يمكن التراجع عن ذلك.",
    "erase.law": "قبل المحو: في بلدان كثيرة يجب على المختبر حفظ التقارير الموقعة لعدة سنوات، حتى إذا طلب المريض الإزالة. اسأل المسؤول عن حماية البيانات في مختبرك.",
    "erase.elsewhere": "لا يستطيع SIRALOOM إزالة النسخ خارجه: نسخك الاحتياطية وملفات التسلسل الأصلية ونظام LIMS والتقارير المرسلة. أزلها أيضًا.",
    "erase.noCase": "افتح الحالة أولًا ثم عد إلى هذه الصفحة.",
    "erase.case": "الحالة المراد محوها",
    "erase.analyses": "التحاليل",
    "erase.files": "الملفات",
    "erase.signed": "التقارير الموقعة",
    "erase.working": "ما زال تحليل لهذه الحالة يعمل. ألغه أولًا.",
    "erase.type": "اكتب معرّف الحالة للتأكيد",
    "erase.why": "لماذا تُمحى؟",
    "erase.choose": "اختر…",
    "erase.passwordHelp": "أدخل كلمة مرورك مرة أخرى لتأكيد هويتك.",
    "erase.button": "محو هذه الحالة نهائيًا",
    "erase.started": "بدأ المحو. تُظهر القائمة أدناه متى ينتهي.",
    "erase.list": "إثبات الحالات الممحوة",
    "erase.listHelp": "لا تذكر القائمة شيئًا عن المريض. للتحقق من حالة، اكتب معرّفها.",
    "erase.check": "هل مُحيت هذه الحالة؟ (المعرّف)",
    "erase.find": "تحقق",
    "erase.none": "لم يُعثر على حالة ممحوة.",
    "erase.when": "التاريخ",
    "erase.who": "بواسطة",
    "erase.state": "الحالة",
    "erase.removed": "ما أُزيل",
    "erase.rows": "سجل",
    "erase.filesWord": "ملف",
    "erase.entries": "قيد تدقيق أُفرغ",
    "erase.failed": "لم ينجح ذلك. حاول مرة أخرى.",
    "signing.password": "كلمة مرورك",
    "signing.passwordHelp": "أدخل كلمة مرورك مرة أخرى: إنها توقيعك على هذا التقرير.",
    "account.kicker": "شخصي",
    "account.title": "حسابي",
    "account.failed": "لم ينجح ذلك. حاول مرة أخرى.",
    "account.passwordsDiffer": "كلمتا المرور الجديدتان غير متطابقتين.",
    "account.passwordChanged": "تم تغيير كلمة المرور. سُجّل خروج الأجهزة الأخرى.",
    "account.secondOn": "فُعّلت الخطوة الثانية. احفظ رموز الاسترداد في مكان آمن.",
    "account.secondOffDone": "أُوقفت الخطوة الثانية.",
    "account.secondRequired": "يطلب مختبرك خطوة ثانية لتسجيل الدخول. أعدّها هنا؛ تُفتح الصفحات الأخرى بعد ذلك.",
    "account.external": "تسجّل الدخول عبر نظام الدخول الخاص بمختبرك. تُدار كلمة المرور والخطوة الثانية هناك.",
    "account.password": "تغيير كلمة المرور",
    "account.current": "كلمة المرور الحالية",
    "account.new": "كلمة المرور الجديدة",
    "account.again": "كلمة المرور الجديدة مرة أخرى",
    "account.change": "تغيير كلمة المرور",
    "account.second": "الخطوة الثانية لتسجيل الدخول",
    "account.secondHelp": "بعد كلمة المرور يطلب SIRALOOM ستة أرقام من تطبيق مصادقة على هاتفك (مثل Google Authenticator أو Microsoft Authenticator أو Aegis). عندئذ لا تكفي كلمة مرور مسروقة وحدها. لا حاجة إلى الإنترنت.",
    "account.isOn": "مفعّلة",
    "account.isOff": "متوقفة",
    "account.codesLeft": "رموز الاسترداد المتبقية",
    "account.recovery": "رموز الاسترداد",
    "account.recoveryHelp": "يعمل كل رمز مرة واحدة بدل الهاتف. تظهر الآن فقط: اطبعها أو احفظها في مكان آمن.",
    "account.setUp": "إعداد الخطوة الثانية",
    "account.scan": "امسح هذه الصورة بتطبيق المصادقة.",
    "account.enter": "أدخل الأرقام الستة التي يعرضها التطبيق.",
    "account.qr": "رمز QR لتطبيق المصادقة",
    "account.byHand": "لا يمكنك المسح؟ اكتب هذا المفتاح في التطبيق:",
    "account.code": "الرمز من تطبيق المصادقة",
    "account.codeOrRecovery": "أو أحد رموز الاسترداد إذا لم يكن الهاتف معك.",
    "account.switchOn": "تفعيل",
    "account.switchOff": "إيقاف",
    "policies.signIn": "تسجيل الدخول وتوقيع التقارير",
    "policies.signInDefault": "الافتراضي: تُطلب كلمة المرور مرة أخرى عند توقيع التقرير، والخطوة الثانية لتسجيل الدخول اختيار شخصي.",
    "policies.passwordAtSigning": "طلب كلمة المرور مرة أخرى عند توقيع التقرير",
    "policies.secondRequired": "الخطوة الثانية لتسجيل الدخول مطلوبة من الجميع (تطبيق مصادقة)",
    "policies.approveSignIn": "اعتماد قواعد الدخول",
    "quality.identical": "التطابق في النسختين",
    "policies.scopeUtr": "المرشحات السريرية والمناطق غير المترجمة (5' و3' UTR)",
    "policies.readLimits": "حدود الاستدعاءات الضعيفة",
    "policies.readLimitsDefault": "لا توجد حدود خاصة بالمختبر: تُستخدم حدود gnomAD المنشورة. يحصل الاستدعاء الأدنى من الحد على تنبيه ولا يُحذف أبدًا.",
    "limits.title": "الحدود التي تقرر النتيجة",
    "limits.intro": "كل رقم في سيرالوم يقرر شيئًا عن المريض، في مكان واحد. يوضح كل رقم من اختاره: معيار منشور، أو مختبرك.",
    "limits.defaultIsNotAValidation": "القيمة الافتراضية ليست تحققًا. إلى أن يثبت مختبرك الحد على عيناته، يذكر البرنامج أن الرقم افتراضي فقط.",
    "limits.whatItDecides": "ما الذي يقرره",
    "limits.value": "القيمة",
    "limits.whoChoseIt": "من اختاره",
    "limits.validation": "التحقق الذي يستند إليه",
    "limits.fixedByStandard": "يحدده معيار منشور",
    "limits.setByLaboratory": "حدده هذا المختبر",
    "limits.programDefault": "القيمة الافتراضية للبرنامج، وليست تحققًا",
    "limits.setElsewhere": "يُضبط مع إعدادات هذا المسار:",
    "limits.notHere": "لا يُضبط هنا",
    "limits.defaultWas": "القيمة الافتراضية للبرنامج:",
    "limits.approve": "اعتماد {count} حد/حدود معدلة",
    "limits.saved": "تم حفظ الحدود. ستستخدمها التحليلات الجديدة.",
    "limits.saveFailed": "لم يتم حفظ الحدود",
    "limits.loadFailed": "تعذر قراءة الحدود",
    "limits.groupCnv": "أعداد النسخ",
    "limits.groupMito": "متغيرات الميتوكوندريا",
    "limits.groupChromosome": "أعداد الكروموسومات",
    "limits.groupIdentity": "هوية العينة والتلوث",
    "limits.groupGeneCopies": "الجينات المكررة",
    "limits.groupRepeats": "التوسعات التكرارية",
    "limits.groupRearrangement": "إعادة الترتيب",
    "limits.groupSnv": "المتغيرات الصغيرة",
    "limits.groupOther": "أخرى",
    "settings.tab.limits": "الحدود",
    "validation.title": "دراسات التحقق",
    "validation.intro": "الدليل خلف كل تحليل: ما الذي قيس، مقابل أي مادة مرجعية، بأي إصدارات وحدود، وما الذي ظهر. يمكن تغيير المسودة؛ أما الدراسة المعتمدة فلا تُغيَّر أبدًا، حتى يظل بإمكان أي تقرير أن يُظهر تحققه كما كان عند التوقيع.",
    "validation.softwareDoesNotDecide": "سيرالوم يذكر ما يدعمه الدليل. أما استخدام التحليل على المرضى، ولأي غرض، فهو قرار مدير المختبر.",
    "validation.none": "لم تُكتب أي دراسة تحقق بعد.",
    "validation.study": "الدراسة",
    "validation.studyTitle": "عنوان الدراسة",
    "validation.status": "الحالة",
    "validation.statusDRAFT": "مسودة",
    "validation.statusAPPROVED": "معتمدة",
    "validation.statusWITHDRAWN": "مسحوبة",
    "validation.whatItConcluded": "ما خلصت إليه",
    "validation.document": "المستند",
    "validation.openReport": "افتح التقرير",
    "validation.approveThis": "اعتمد هذه الدراسة",
    "validation.sign": "وقّع الاعتماد",
    "validation.withdraw": "اسحب",
    "validation.approved": "اعتُمدت الدراسة. صارت الآن ثابتة ويمكن تسميتها تحققًا لهذا التحليل.",
    "validation.withdrawn": "سُحبت الدراسة. تبقى قابلة للقراءة، ولا يجوز لأي إعداد أن يسميها.",
    "validation.written": "حُفظت المسودة. يعتمدها مدير المختبر قبل أن تُعد تحققًا.",
    "validation.writeNew": "اكتب دراسة جديدة",
    "validation.saveDraft": "احفظ المسودة",
    "validation.draftIsNotApproved": "المسودة ليست تحققًا. تصير تحققًا حين يوقّعها مدير المختبر.",
    "validation.replacesAnother": "تحل محل دراسة سابقة",
    "validation.analysis": "التحليل الذي جرى التحقق منه",
    "validation.author": "كتبها",
    "validation.siraloomVersion": "إصدار سيرالوم",
    "validation.caller": "برنامج استدعاء المتغيرات وإصداره",
    "validation.build": "الجينوم المرجعي",
    "validation.intendedUse": "فيم يُستخدم هذا التحليل: العينة، المرضى، السؤال",
    "validation.notValidatedFor": "لم يجر التحقق منه لأجل (سطر لكل بند)",
    "validation.comparison": "كيف جرت المقارنة",
    "validation.materials": "المادة المرجعية",
    "validation.material": "المادة",
    "validation.version": "الإصدار",
    "validation.source": "المصدر",
    "validation.regions": "المناطق",
    "validation.samples": "العينات",
    "validation.note": "ملاحظة",
    "validation.agreements": "ما ظهر، لكل نوع من المتغيرات",
    "validation.variantType": "نوع المتغير",
    "validation.expected": "في المادة",
    "validation.found": "وُجد",
    "validation.wrongGenotype": "نمط وراثي خاطئ",
    "validation.extra": "زائد",
    "validation.repeats": "القياسات المكررة",
    "validation.repeatKind": "النوع",
    "validation.compared": "قُورن",
    "validation.same": "مطابق",
    "validation.detection": "سلسلة التخفيف أو الخلط",
    "validation.level": "المستوى (نسبة، مثل 0.05)",
    "validation.replicates": "المكررات",
    "validation.detected": "كُشف",
    "validation.deviations": "ما لم يُختبر، أو ما جرى على خلاف الخطة (سطر لكل بند)",
    "validation.confirmationPolicy": "كيف تُؤكَّد النتيجة المبلّغ عنها",
    "validation.addRow": "أضف صفًا",
    "validation.removeRow": "احذف",
    "validation.loadFailed": "تعذر تحميل دراسات التحقق.",
    "validation.saveFailed": "تعذر الحفظ.",
    "validation.reportFailed": "تعذر فتح التقرير.",
    "validation.laneSnv": "تفسير المتغيرات المفردة والإدخال والحذف",
    "validation.laneCnv": "تفسير أعداد النسخ",
    "validation.laneMito": "تفسير الميتوكوندريا",
    "validation.laneGeneCopies": "تفسير الجينات المكررة",
    "validation.laneRepeats": "تفسير التوسعات المتكررة",
    "validation.laneRearrangements": "تفسير إعادة الترتيب",
    "validation.laneChromosomes": "تفسير أعداد الكروموسومات",
    "validation.laneMedicines": "تفسير الأدوية و HLA",
    "validation.laneOther": "تحليل آخر",
    "settings.tab.validation": "التحقق",
    "policies.readDepth": "أقل عدد للقراءات",
    "policies.readDepthOne": "أقل عدد للقراءات على نسخة واحدة (X وY لدى الذكور)",
    "policies.readQuality": "أقل جودة للنمط الجيني (GQ)",
    "policies.readFraction": "أقل حصة من القراءات لاستدعاء متغاير الزيجوت (0 إلى 0.5)",
    "policies.approveReadLimits": "اعتماد الحدود",
    "review.reads": "القراءات (المريض)",
    "review.readsOf": "قراءة تحمل المتغير",
    "policies.lofClinGen": "تنشر ClinGen هذه القائمة مجانًا:",
    "policies.lofClinGenHelp": "تُحمَّل الجينات التي تتوفر لها أدلة كافية على أن فقدان نسخة واحدة يسبب المرض (الدرجة 3). راجع القائمة ثم اعتمدها.",
    "policies.lofRecessive": "تحميل جينات الأمراض المتنحية أيضًا (الدرجة 30). تمنح ClinGen هذه الدرجة بحسب نمط الوراثة لا بحسب فقدان الوظيفة: راجعها.",
    "policies.lofNone": "لم يوجد في الملف أي جين بهذه الدرجة.",
    "integration.onlyProblems": "الرسائل التي بها مشكلة فقط",
    "integration.noProblems": "لا توجد رسالة بها مشكلة.",
    "order.cancelled": "أُلغي الطلب",
    "order.cancelledOn": "ألغى المستشفى هذا الطلب في",
    "order.cancelReason": "السبب المذكور:",
    "order.cancelledHelp": "لن يبدأ أي تحليل لهذه الحالة ولن يُوقَّع أي تقرير. لا يُوقَف تحليل قيد التشغيل؛ يمكنك إلغاؤه في صفحة التحليل.",
    "order.continue": "متابعة الحالة",
    "order.continueAsk": "لماذا يتابع المختبر رغم إلغاء الطلب؟ يُحفظ السبب في سجل التدقيق.",
    "integration.connection": "اتصال هذا التثبيت",
    "integration.line": "الخط المباشر لطلبات HL7 v2 (MLLP)",
    "integration.lineOff": "متوقف. لاستخدامه يضبط مسؤول النظام LIMS_MLLP_PORT وLIMS_MLLP_KEY وLIMS_MLLP_ALLOWED_SOURCES في ملف إعدادات الخادم.",
    "integration.lineAnswers": "يعمل، المنفذ",
    "integration.lineSilent": "مُشغَّل لكنه لا يستجيب، المنفذ",
    "integration.lineKeyInvalid": "مفتاح التكامل مفقود أو ملغى: تُرفض الطلبات.",
    "integration.lineFrom": "يقبل الطلبات من",
    "integration.lineEncrypted": "مشفّر (TLS)",
    "integration.linePlain": "غير مشفّر: استخدمه داخل شبكة المختبر فقط",
    "integration.resultHosts": "يجوز إرسال النتائج الموقّعة إلى",
    "integration.resultHostsNone": "لا يوجد جهاز بعد (INTEGRATION_RESULT_ALLOWED_HOSTS فارغ)",
    "workspace.preparingStep": "قيد التحضير: يجري تسجيل المتغيرات",
    "workspace.reanalysisEarlier": "إشعارات سابقة لهذه الحالة",
    "workspace.reanalysisCoversAll": "إعادة تحليل واحدة تستخدم كل البيانات الحالية، وتجيب عن هذه الإشعارات أيضًا.",
    "integration.changeCodes": "تعديل القائمة الحالية",
    "integration.removeCode": "إزالة",
    "dataSources.replaced": "إصدارات مستبدلة ما زالت على القرص",
    "dataSources.replacedHelp": "يحتفظ SIRALOOM بنسخته من كل إصدار. يمكن حذف إصدار مستبدل لتوفير مساحة على القرص. يبقى ملفك الأصلي وكل النتائج السابقة. لاستخدام الإصدار مرة أخرى، ثبّته من جديد.",
    "dataSources.replacedInUse": "استخدم هذا الإصدار تحليل غير مكتمل خلال آخر 30 يومًا.",
    "dataSources.removeFiles": "حذف الملفات",
    "dataSources.removeReason": "السبب (10 أحرف على الأقل)",
    "dataSources.removeConfirm": "احذف هذه الملفات",
    "dataSources.freed": "المساحة المحررة:",
    "reanalysis.search": "ابحث عن حالة",
    "reanalysis.searchButton": "بحث",
    "reanalysis.waitingCount": "بانتظار القرار",
    "reanalysis.shownCount": "معروضة",
    "reanalysis.more": "عرض المزيد",
    "review.familyPending": "ما زالت نتائج الأقارب قيد القراءة. انتظرها قبل اتخاذ القرار: الوراثة غير معروفة بعد.",
    "triage.familyPending": "ما زالت نتائج الأقارب قيد القراءة. لا تعرف هذه القائمة بعد أي المتغيرات موروثة وأيها جديدة. ستُحدَّث تلقائيًا عندما تصبح جاهزة.",
    "triage.familyFailed": "تعذرت قراءة نتائج الأقارب. لا تستخدم هذه القائمة بيانات العائلة.",
    "triage.openFamily": "افتح صفحة العائلة",
    "review.followupDone": "تمّ التنفيذ",
    "review.followupCancel": "إلغاء الخطة",
    "review.followupChanged": "تم تحديث خطة المتابعة.",
    "triage.parentsDoNotFit": "أنماط المريض الجينية لا تتوافق مع الوالدين المسجلين. قد تكون عينة قد بُدّلت، أو أن شخصًا في شجرة العائلة ليس الوالد البيولوجي. لا تعتمد على \"متغير جديد\" أو \"متغير من كل والد\" قبل حل ذلك.",
    "candidates.part.known": "متغير معروف",
    "facts.classification": "التصنيف",
    "facts.reviewStatus": "حالة المراجعة",
    "facts.condition": "الحالة المرضية",
    "facts.submitter": "الجهة المقدِّمة",
    "facts.hgmdClass": "فئة HGMD",
    "facts.rankscore": "درجة الترتيب",
    "facts.accession": "رقم السجل",
    "facts.disease": "المرض",
    "facts.inheritance": "نمط الوراثة",
    "facts.validity": "صحة علاقة الجين بالمرض",
    "facts.diseaseId": "رقم المرض",
    "facts.panel": "لجنة الخبراء",
    "facts.matches": "أعراض المريض التي تنتمي إلى هذا المرض",
    "facts.noMatches": "لا يوجد أي من الأعراض المسجلة ضمن هذا المرض.",
    "sourceUse.title": "ما قدّمه كل مصدر",
    "sourceUse.help": "عدد الأسئلة عن المتغيرات المرشحة وجيناتها التي وُجهت إلى كل مصدر، وعدد ما أمكنه الإجابة عنه.",
    "sourceUse.source": "المصدر",
    "sourceUse.asked": "الأسئلة",
    "sourceUse.answered": "الإجابات",
    "sourceUse.USED": "مستخدم",
    "sourceUse.NOT_ASKED": "لم يُسأل",
    "sourceUse.NO_ANSWER": "لا إجابة",
    "sourceUse.FAILED": "فشل",
    "review.databases": "ClinVar / HGMD",
    "review.databasesNone": "هذا المتغير غير موجود في ClinVar أو في أي قاعدة بيانات متغيرات أخرى مثبتة.",
    "review.singleSubmissions": "التقديمات الفردية",
    "review.gateNotAssessed": "لم يُقيَّم بعد",
    "common.fingerprint": "بصمة الملف (تثبت أن الملف لم يتغير)",
    "review.secondaryPolicyNeeded": "أدخل اسم وإصدار سياسة مختبركم للنتائج الثانوية لحفظ القرار.",
    "policies.ranking": "ترتيب الجينات حسب علامات المريض (Exomiser)",
    "policies.rankingHelp": "المعرفة التي يقارنها Exomiser بالمريض. جميع الأنواع: خرج عدد أقل من جينات المرض عن المراتب العشر الأولى لدى 100 مريض في اختبارنا. بيانات الإنسان فقط: عدد أكبر من جينات المرض في المرتبة الأولى، والنتيجة الأفضل في دراسة منشورة على 386 مريضًا. تحقق من الاختيار باستخدام حالاتكم المحلولة.",
    "policies.rankingDefault": "جميع الأنواع (الافتراضي).",
    "policies.rankingMode": "المعرفة المستخدمة",
    "policies.rankingAll": "جميع الأنواع: الإنسان والفأر والسمك",
    "policies.rankingHuman": "بيانات الإنسان فقط",
    "policies.approveRanking": "اعتماد ترتيب الجينات",
    "operations.otherRoles": "هذه الصفحة لمدير المختبر والمسؤول وأخصائي المعلوماتية الحيوية وعالم المختبر.",
    "resources.checkFirst": "شغّل التأهيل أولاً: لا يوجد فحص ناجح لهذا الإصدار برقم النسخة هذا.",
    "review.fStatus": "الحالة",
    "review.fMethod": "الطريقة",
    "review.fResult": "النتيجة",
    "review.fLaboratory": "المختبر",
    "review.fAccession": "رقم القيد",
    "review.fAction": "الإجراء",
    "review.fDue": "تاريخ الاستحقاق",
    "review.fPolicy": "سياسة المختبر",
    "review.fPolicyVersion": "إصدار السياسة",
    "review.fConsent": "موافقة المريض",
    "review.fDisposition": "القرار",
    "review.fStrength": "قوة المعيار",
    "reports.decisionCount": "القرارات",
    "reports.reportableCount": "للإبلاغ",
    "review.unconfirmed": "معبأة ولكن لم تُؤكَّد، لذلك لا تُحتسب في التصنيف:",
    "review.unconfirmedAsk": "هل تعتمد التصنيف بدونها؟",
    "pedigree.genotypesMerged": "جُمعت ملفات العائلة معًا (دمج) ولم يُجرَ لها استدعاء مشترك. عندما لا يوجد سجل لأحد الأقارب فهذا يعني أن الموضع لم يُفحص: يعرضه SIRALOOM على أنه غير مفحوص، وليس على أنه «لا يحمله». لتقييم المتغيرات المستجدة والانعزال العائلي اطلب ملفًا باستدعاء مشترك.",
    "pedigree.genotypesNotExamined": "مواضع لم تُفحص لدى الأقارب",
    "quality.recordsSplit": "تحتوي بعض السجلات على أكثر من تغيير؛ كل تغيير متغير مستقل، لذلك يزيد عدد المتغيرات على عدد السجلات.",
    "phenotypeIntake.orderSection": "من طلب الفحص",
    "phenotypeIntake.orderHelp": "وصلت مع الطلب من نظام المختبر. اقبل العلامة لتسجيلها؛ لا يستخدم التحليل إلا العلامات المسجّلة.",
    "phenotypeIntake.orderDiagnoses": "التشخيصات في الطلب",
    "cases.specimenUnnamed": "عينة الطلب (بلا معرّف)",
    "cases.completeOrdered": "سجّل الطلب القادم من نظام المختبر هذه العينة. أدخل معرّفها واسم العينة المستخدم في ملف VCF.",
    "cases.completeSpecimen": "احفظ العينة",
    "review.openLofList": "افتح قائمة الجينات",
    "quality.checkGate": "تحقق من بوابة الجودة",
    "workspace.signElsewhere": "هذا التقرير مسودة. تُقرأ وتُوقّع في تبويب قابلية الإبلاغ.",
    "workspace.openReportability": "افتح تبويب قابلية الإبلاغ",
    "caseTabs.onlyPanel": "يفسر هذا التحليل جينات هذه اللوحة فقط:",
    "caseTabs.onlyPanelHelp": "توجد المتغيرات في الجينات الأخرى في تبويب المتغيرات مع الإشارة إلى أنها خارج اللوحة.",
    "caseTabs.changed.GENE_PANEL": "لوحة الجينات",
    "policies.basis": "الأساس (تقييم المختبر)",
    "policies.criteriaForGene": "المعايير التي يمكن اقتراحها لهذا الجين",
    "policies.code.PP2": "المتغيرات مغلوطة المعنى سبب شائع ونادرًا ما تكون حميدة",
    "policies.code.BP1": "تسبب المرضَ أساسًا التغيرات البتّارة",
    "policies.code.BS2": "يوجد لدى بالغين أصحاء مع أن المرض يبدأ مبكرًا",
    "policies.code.PM1": "يقع التغير في منطقة حرجة من البروتين",
    "policies.pp2bp1": "يتعارض PP2 مع BP1.",
    "policies.bs2Inheritance": "نمط الوراثة لـ BS2",
    "policies.bs2AR": "متنحٍ: تُحسب الحالات متماثلة الزيجوت",
    "policies.bs2AD": "سائد: تُحسب الحالات متغايرة الزيجوت",
    "policies.bs2Minimum": "عدد الحاملين الأصحاء المطلوب",
    "policies.pm1Regions": "مناطق البروتين في نسخة MANE Select، واحدة في كل سطر: البداية-النهاية الاسم",
    "policies.listWaiting": "قائمة جديدة تنتظر الاعتماد أدناه",
    "policies.listApproved": "القائمة المعتمدة",
    "policies.findGene": "ابحث عن جين",
    "policies.findMore": "اكتب اسم الجين للعثور على البقية.",
    "panels.genesStored": "جينًا",
    "panels.renamed": "أسماء قديمة استُبدلت",
    "panels.removedFromCase": "أُزيلت اللوحة من الحالة. تحتفظ التحليلات السابقة باللوحة التي أُجريت بها.",
    "panels.currentCase": "الحالة المفتوحة",
    "panels.greenOfAll": "الجينات المستخدمة / في اللوحة",
    "panels.ownPanel": "لوحة المختبر",
    "panels.removeFromCase": "إزالة من هذه الحالة",
    "panels.showGenes": "عرض الجينات",
    "panels.level3": "مستخدمة (أخضر)",
    "panels.level2": "غير مستخدمة: أدلة متوسطة (كهرماني)",
    "panels.level1": "غير مستخدمة: أدلة ضعيفة (أحمر)",
    "panels.level0": "غير مستخدمة: بلا تقييم",
    "panels.keepUnknown": "راجعت هذه الأسماء. أبقها كما هي؛ لن تطابق إلا توصيفًا يحمل الاسم نفسه تمامًا.",
    "reports.stillNeeded": "ما زال مطلوبًا قبل هذا التقرير",
    "review.asideBefore": "أُغلق في التحليل السابق",
    "review.asideEvidenceChanged": "تغيرت الأدلة منذ ذلك الحين",
    "review.asideAsBefore": "أغلق مجددًا كما في التحليل السابق",
    "review.asideAsBeforeHelp": "فقط المتغيرات التي لم تتغير معاييرها ولا تصنيفها في ClinVar، ويبقى لكل منها سببه السابق. إذا تغيرت أعراض المريض فراجعها أولًا.",
    "review.technicalDetails": "تفاصيل تقنية",
    "reports.comment": "التفسير والتوصيات للتقرير",
    "reports.commentHelp": "يُطبع في التقرير كما تكتبه. مثال: يُنصح بالاستشارة الوراثية؛ ويمكن طلب إعادة التحليل بعد سنة.",
    "reports.messageSigned": "تم توقيع التقرير. افتح ملف PDF لإرساله.",
    "qcMetric.mean_genome_coverage": "متوسط تغطية الجينوم (×)",
    "workspace.waitsForSignature": "تُغلق عند توقيع التقرير",
    "workspace.workingFiles": "ملفات العمل التي أنشأها SIRALOOM",
    "phenotypeIntake.moreDetail": "تفاصيل أكثر: البداية والشدة وموضع الجسم والتكرار (اختياري)",
    "phenotypeIntake.remove": "إزالة",
    "phenotypeIntake.removeReason": "لماذا تُزال هذه العلامة؟ يُحفظ السبب في سجل التدقيق.",
    "phenotypeIntake.removed": "أُزيلت العلامة",
    "reports.negative": "لا يوجد متغير للإبلاغ عنه",
    "reports.negativeHelp": "لا يوجد متغير مرشح يحتاج إلى قرار. أنشئ المسودة واقرأها ثم وقّعها كتقرير سلبي.",
    "reports.signoutWaits": "قرّر بشأن كل متغير أعلاه أولًا؛ بعدها يمكن توقيع هذا التقرير.",
    "caseTabs.changed": "سُجّل بعد أن قرأ هذا التحليل الحالة:",
    "caseTabs.changed.PHENOTYPES": "العلامات السريرية",
    "caseTabs.changed.FAMILY": "معلومات العائلة",
    "caseTabs.changed.REFERRAL": "الإحالة",
    "caseTabs.changedHelp": "هذا التحليل وتقريره لا يستخدمانه.",
    "caseTabs.changedStart": "ابدأ تحليلًا جديدًا لاستخدامه",
    "quality.sexNotKnown": "غير معروف",
    "quality.changeValues": "تعديل القيم",
    "quality.enterValues": "إدخال قيم هذه العينة",
    "qcMetric.mean_target_coverage": "متوسط تغطية المنطقة المستهدفة (×)",
    "qcMetric.mean_coverage": "متوسط التغطية (×)",
    "qcMetric.contamination_pct": "التلوث (%)",
    "qcMetric.pct_duplicate_reads": "القراءات المكررة (%)",
    "qcMetric.pct_target_bases": "قواعد المنطقة المستهدفة المقروءة {n}× أو أكثر (%)",
    "qcMetric.pct_genome_bases": "قواعد الجينوم المقروءة {n}× أو أكثر (%)",
    "variants.noCandidates": "لا يبقى أي متغير مرشح بعد قواعد التكرار والتأثير. اختر «الكل» لرؤية كل المتغيرات.",
    "review.nothingToClassify": "لا يوجد متغير مرشح، لذا لا يحتاج أي متغير إلى تصنيف. النتيجة سلبية؛ أعدّ التقرير ضمن «قابلية الإبلاغ».",
    "workspace.startHere": "بدء التحليل",
    "workspace.fileToAnalyse": "الملف المطلوب تحليله",
    "workspace.selectFile": "اختر ملفًا…",
    "workspace.noFileYet": "لا يوجد ملف مفحوص في هذه الحالة بعد",
    "workspace.addFile": "إضافة ملف آخر إلى هذه الحالة",
    "policies.caseAccess": "من يمكنه فتح الحالة",
    "policies.caseAccessDefault": "يمكن للأشخاص المعيّنين للحالة فقط فتحها (الافتراضي).",
    "policies.caseAccessMode": "الوصول إلى الحالات",
    "policies.caseAccessAssigned": "المعيّنون للحالة فقط",
    "policies.caseAccessAll": "جميع أعضاء المختبر، كل حسب دوره",
    "policies.approveCaseAccess": "اعتماد الوصول إلى الحالات",
    "caseAccess.openToMembers": "يمكن لجميع أعضاء المختبر فتح هذه الحالة، كل حسب دوره. حُدد ذلك في إعدادات المختبر:",
    "cases.noSampleInFile": "لم يُعثر على اسم عينة في هذا الملف. تحقق من أنه ملف VCF يحتوي على أنماط المريض الجينية.",
    "cases.readSampleName": "اختر ملف VCF لقراءة اسم العينة",
    "cases.readSampleHelp": "يجب أن يطابق الاسم ما هو مكتوب في الملف. لا يُرفع شيء بعد.",
    "cases.samplesInFile": "العينات في الملف:",
    "cases.uploadPicked": "رفع {name}",
    "callerAcceptance.title": "هذا الملف ينتظر مدير المختبر",
    "callerAcceptance.waiting": "يمكن بدء التحليل بعد أن يقبل مدير المختبر أداة الاستدعاء هذه. تم إبلاغ المديرين؛ يفتحون هذه الحالة ويقررون هنا.",
    "callerAcceptance.explain": "تكتب أداة الاستدعاء هذا الحقل بطريقة تختلف عن معيار VCF. يحفظه SIRALOOM كما هو ولا يستخدمه في الحساب. اقبله إذا تحقق مختبرك من صلاحية هذه الأداة.",
    "callerAcceptance.sop": "مرجع إجراء التشغيل القياسي",
    "callerAcceptance.reason": "السبب (10 أحرف على الأقل)",
    "callerAcceptance.all": "القبول لكل ملفات هذا الإصدار من الأداة حتى لا يُسأل عنه مجددًا",
    "callerAcceptance.accept": "قبول",
    "callerAcceptance.reject": "عدم قبول هذا الملف",
    "fileCheck.caller": "أداة استدعاء المتغيرات",
    "fileCheck.samples": "العينات في الملف",
    "fileCheck.records": "المتغيرات",
    "fileCheck.build": "الجينوم المرجعي في الملف",
    "fileCheck.format": "الصيغة",
    "fileCheck.technical": "التفاصيل التقنية",
    "work.waitingDirector": "بانتظار قبول المدير لأداة الاستدعاء",
    "expertPanels.completed": "{n} منها قُرئت بشكل أكمل وتحتاج إلى اعتماد من جديد.",
    "cutoffs.manualList": "قواعد تبقى للمراجع",
    "expertPanels.title": "قواعد لجان الخبراء",
    "expertPanels.lead": "تنشر لجان خبراء ClinGen قواعد ACMG خاصة ببعض الجينات. أضفها واعتمدها مرة واحدة، فيستخدم كل تحليل جديد قواعد اللجنة لجيناتها. وتستخدم بقية الجينات القواعد العامة أعلاه.",
    "expertPanels.imported": "مجموعات القواعد المضافة",
    "expertPanels.genes": "الجينات",
    "expertPanels.waiting": "بانتظار الاعتماد",
    "expertPanels.inUse": "مستخدمة في التحاليل الجديدة",
    "expertPanels.fromInternet": "إضافة من موقع ClinGen",
    "expertPanels.fromCopy": "إضافة من النسخة المرفقة مع SIRALOOM ({n} مجموعة قواعد، بيانات ClinGen بتاريخ {date})",
    "expertPanels.reading": "جارٍ قراءة القواعد… نحو نصف دقيقة",
    "expertPanels.added": "أُضيفت {n} مجموعة قواعد، و{old} كانت موجودة.",
    "expertPanels.notRead": "لم يستجب الموقع لـ",
    "expertPanels.reason": "السبب (10 أحرف على الأقل)",
    "expertPanels.reference": "مرجع إجراء التشغيل القياسي",
    "expertPanels.approve": "اعتماد {n} مجموعة قواعد",
    "expertPanels.approving": "جارٍ الاعتماد…",
    "expertPanels.approvedNow": "اعتُمدت {n} مجموعة قواعد. التالي: اعتمد حدود التكرار الخاصة بها في أسفل هذه الصفحة.",
    "expertPanels.flagged": "أُضيفت {n} حالة منتهية إلى صندوق إعادة التحليل.",
    "expertPanels.working": "يجري وضع القواعد المعتمدة قيد الاستخدام. يستغرق ذلك نحو دقيقة.",
    "expertPanels.notInUse": "بعض القواعد المعتمدة غير مستخدمة في التحاليل بعد.",
    "expertPanels.openReference": "فتح البيانات المرجعية",
    "reanalysis.case": "الحالة",
    "reanalysis.analysis": "التحليل",
    "reanalysis.notNeeded": "غير مطلوبة",
    "reanalysis.notNeededReason": "سبب عدم الحاجة إلى إعادة هذه الحالة",
    "reanalysis.confirmNotNeeded": "تسجيل القرار",
    "reanalysis.cancel": "إلغاء",
    "reanalysis.declined": "تم التسجيل: لا حاجة إلى إعادة التحليل.",
    "resources.advanced": "جميع الإصدارات المسجلة والتسجيل اليدوي",
    "resources.advancedHelp": "للحالات الخاصة: مصادر أخرى وتفاصيل كل فحص والتخزين.",
    "dataSources.title": "البيانات المرجعية",
    "dataSources.help": "انسخ ملف الناشر إلى مجلد البيانات المرجعية على جهاز SIRALOOM الخاص بمختبرك ثم اختره هنا، وسيقوم SIRALOOM بفحصه وتثبيته. بعد ذلك يعتمده مدير المختبر. لا تستخدم التحاليل إلا الإصدارات المعتمدة.",
    "dataSources.folder": "المجلد على الخادم: «references» في مجلد بيانات SIRALOOM، ويراه SIRALOOM باسم",
    "dataSources.noFolder": "لم يُحدَّد مجلد للملفات المرجعية على جهاز SIRALOOM في مختبرك. يضبط قسم تقنية المعلومات RESOURCE_STAGING_LOCAL_SOURCE_ROOTS في ملف إعدادات SIRALOOM ثم يعيد تشغيله.",
    "dataSources.truncated": "يحتوي المجلد على ملفات كثيرة جدًا لا يمكن فحصها كلها. انقل الملفات المرجعية إلى أعلى المجلد.",
    "dataSources.loading": "جارٍ البحث عن الملفات المرجعية…",
    "dataSources.lookAgain": "ابحث عن الملفات مجددًا",
    "dataSources.need.REQUIRED": "مطلوب",
    "dataSources.need.RECOMMENDED": "موصى به",
    "dataSources.need.OPTIONAL": "اختياري",
    "dataSources.licence": "يحتاج إلى ترخيص",
    "dataSources.inUse": "قيد الاستخدام",
    "dataSources.notInstalled": "غير مثبت",
    "dataSources.newRelease": "تثبيت إصدار جديد",
    "dataSources.install": "تثبيت",
    "dataSources.cancel": "إلغاء",
    "dataSources.scoresRead": "درجات التنبؤ المقروءة معه:",
    "dataSources.use.reference": "تسلسل الجينوم الذي يُفحص كل متغير مقابله.",
    "dataSources.use.vep": "يحدد الجين والنسخة وتغير البروتين لكل متغير.",
    "dataSources.use.gnomad": "مدى تكرار المتغير في عموم السكان.",
    "dataSources.use.clingen_rules": "مجموعات القواعد المستخدمة لتصنيف المتغيرات. استوردها واعتمدها أولًا في صفحة مواصفات ACMG.",
    "dataSources.use.clinvar": "تصنيفات نشرتها مختبرات أخرى.",
    "dataSources.use.hpo": "قاموس السمات السريرية المستخدم لتسجيل ما لدى المريض.",
    "dataSources.use.hpoa": "السمات السريرية لكل مرض؛ تُستخدم لمطابقة المريض مع مرض.",
    "dataSources.use.clingen_validity": "مدى ثبوت العلاقة بين الجين والمرض.",
    "dataSources.use.omim": "الجينات والأمراض التي تسببها مع نمط الوراثة.",
    "dataSources.use.hgmd": "المتغيرات المسببة للأمراض المنشورة في الأدبيات.",
    "dataSources.use.exomiser": "يرتب المتغيرات حسب مطابقتها للسمات السريرية للمريض.",
    "dataSources.chooseFile": "اختر الملف",
    "dataSources.noFile": "لم يُعثر على ملف مناسب في المجلد أعلاه.",
    "dataSources.getFile": "الملف المطلوب تنزيله:",
    "dataSources.fromInternet": "نزّله الآن من NCBI (حوالي 1 غيغابايت؛ يحتاج إلى الإنترنت)",
    "dataSources.ownRules": "مجموعات القواعد المعتمدة في هذا التثبيت",
    "dataSources.release": "الإصدار (غير مكتوب في الملف)",
    "dataSources.licenceReference": "مرجع ترخيص مختبرك",
    "dataSources.licenceExample": "رقم العقد والتاريخ",
    "dataSources.scores": "درجات التنبؤ التي تُقرأ معه",
    "dataSources.noScores": "لم يُعثر على ملفات درجات (REVEL وAlphaMissense وSpliceAI وCADD) في المجلد.",
    "dataSources.problem.INDEX_MISSING": "ملف الفهرس (.tbi) مفقود.",
    "dataSources.problem.FILE_MISSING": "أحد الملفين مفقود.",
    "dataSources.problem.CHECKSUM_FILE_MISSING": "الملف md5checksums.txt مفقود بجانبه.",
    "dataSources.problem.EXOMISER_PARTS_MISSING": "لم يُعثر على مجلدات البيانات (…_hg38، …_phenotype).",
    "dataSources.step.CHECKING_FILES": "جارٍ قراءة الملف…",
    "dataSources.step.UNPACKING": "جارٍ فك ضغط ذاكرة التعليقات…",
    "dataSources.step.DOWNLOADING": "جارٍ تنزيل الجينوم المرجعي وتجهيزه…",
    "dataSources.step.BUILDING_REFERENCE": "جارٍ تجهيز الجينوم المرجعي…",
    "dataSources.step.COPYING": "جارٍ نسخ الملف…",
    "dataSources.step.CHECKING": "جارٍ فحص الإصدار بإجابات معروفة…",
    "dataSources.startedAt": "بدأ في",
    "dataSources.mayLeave": "يمكنك مغادرة هذه الصفحة؛ قد تستغرق الملفات الكبيرة عدة ساعات.",
    "dataSources.failed": "لم يتم التثبيت.",
    "dataSources.readyToApprove": "تم الفحص وهو جاهز للاعتماد:",
    "dataSources.installedBy": "ثبّته",
    "dataSources.replaces": "سيحل محل",
    "dataSources.replacesHelp": "تظهر الحالات المكتملة التي قد تتأثر ضمن إعادة التحليل.",
    "dataSources.reason": "سبب القرار",
    "dataSources.reasonExample": "مثال: تمت مراجعة الإصدار وفق SOP-BI-004",
    "dataSources.approve": "اعتماد واستخدام",
    "dataSources.refuse": "رفض",
    "dataSources.directorApproves": "يعتمده مدير المختبر في هذه الصفحة.",
    "workspace.reanalysisWhy": "لماذا يُعاد التحليل؟",
    "workspace.reanalysisWhyPlaceholder": "إصدار جديد من ClinVar؛ أعراض جديدة لدى المريض؛ طلب من الطبيب",
    "quality.earlierHelp": "يوجد تحليل سابق للملف نفسه مع قيم جودة من مختبركم. القياس هو نفسه، فيمكنكم نسخها وإعادة تقييم البوابة فقط.",
    "quality.earlierCopy": "نسخ القيم السابقة",
    "quality.earlierCopied": "تم نسخ القيم. افحصوا البوابة الآن",
    "review.saved.ACCEPT": "تم القبول والحفظ",
    "review.saved.MODIFY": "تم التعديل والحفظ",
    "review.saved.REJECT": "تم الرفض والحفظ",
    "review.earlierTitle": "قرارات مختبركم السابقة بشأن هذا المتغير",
    "review.earlierCases": "حالات أخرى تحمله",
    "review.earlierSameCase": "هذا المريض",
    "review.earlierUse": "استخدامه كنقطة بداية",
    "review.earlierUsed": "تمت تعبئة المرض والنصوص وقوة المعايير أدناه. راجعوا كل معيار وأكدوه.",
    "review.earlierReason": "وفق القرار السابق في الحالة",
    "review.earlier": "وقّعه مختبركم سابقاً بتصنيف",
    "workspace.anotherFile": "بدء تحليل بملف أو إعداد آخر",
    "settings.invitationRevoked": "سُحبت الدعوة.",
    "settings.pendingInvitations": "دعوات بانتظار القبول",
    "settings.validUntil": "صالحة حتى",
    "policies.lofGene": "إضافة جين",
    "policies.lofBasis": "لماذا يسبب فقدان الوظيفة المرض",
    "policies.lofReference": "رابط المصدر",
    "policies.lofAdd": "إضافة الجين إلى القائمة",
    "integration.testCode": "رمز الفحص في نظام المختبر",
    "integration.testProfile": "التحليل المطلوب",
    "integration.addCode": "إضافة الرمز",
    "cases.stage": "مرحلة الحالة",
    "cases.noPatientDetails": "لم تُسجل بيانات المريض بعد",
    "cases.vcfSample": "عينة VCF",
    "workspace.noReportedFinding": "لا يوجد متغير مُبلَّغ عنه.",
    "cases.nextFollow": "متابعة التحليل",
    "cases.nextProblem": "معرفة سبب التوقف",
    "cases.nextReview": "مراجعة المتغيرات",
    "cases.nextSign": "فحص التقرير وتوقيعه",
    "cases.nextReport": "فتح التقرير الموقع",
    "cases.nextStart": "بدء التحليل",
    "cases.nextIntake": "إكمال بيانات الحالة",
    "reports.outdatedHelp": "تغيّر تصنيف بعد قرار الإبلاغ. اضغط «تقييم قابلية الإبلاغ» ثم اتخذ القرار من جديد.",
    "reports.olderDraft": "استُبدلت بمسودة أحدث",
    "review.reopen": "إعادة الفتح للتصحيح",
    "review.reopenHelp": "قبل توقيع التقرير. اكتب السبب أولاً. يجب إعادة قرار الإبلاغ ومسودة التقرير.",
    "review.reopened": "أُعيد الفتح. صحّحه واعتمده، ثم أعد قرار الإبلاغ وأنشئ مسودة جديدة.",
    "audit.automatic": "SIRALOOM (تلقائي)",
    "setup.stepsTitle": "قبل أول مريض",
    "setup.done": "تم",
    "setup.toDo": "مطلوب",
    "setup.stillMissing": "لا يزال ناقصاً:",
    "setup.step.identity": "بيانات المختبر في التقرير",
    "setup.stepHelp.identity": "الاسم والعنوان والاعتماد والمدير، تُطبع في كل تقرير. يعتمدها مدير المختبر.",
    "setup.step.people": "دعوة العاملين",
    "setup.stepHelp.people": "على الأقل مدير المختبر وأخصائي وراثة سريرية.",
    "setup.step.data": "البيانات المرجعية",
    "setup.stepHelp.data": "الجينوم المرجعي وVEP وgnomAD وClinVar مثبتة ومعتمدة.",
    "setup.step.rules": "اعتماد قواعد ACMG",
    "setup.stepHelp.rules": "القواعد والحدود التي يصنف بها مختبركم.",
    "setup.step.assay": "إضافة الفحص وحدود الجودة",
    "setup.stepHelp.assay": "ملف لكل فحص: لوحة جينات أو إكسوم أو جينوم.",
    "setup.step.case": "إنشاء أول حالة",
    "setup.stepHelp.case": "ابدأ بعينة تعرف نتيجتها مسبقاً.",
    "setup.step.report": "توقيع أول تقرير",
    "setup.stepHelp.report": "راجع المتغيرات وافحص التقرير ثم وقّعه.",
    "waiting.review": "بانتظار مراجعة المتغيرات",
    "waiting.reviewHelp": "حالات انتهى تحليلها وتحتاج متغيراتها إلى قرار. الأقدم أولاً.",
    "waiting.reports": "بانتظار التوقيع",
    "waiting.reportsHelp": "حالات لها مسودة تقرير للفحص والتوقيع. الأقدم أولاً.",
    "waiting.none": "لا يوجد شيء بالانتظار.",
    "review.ownClass": "اختر التصنيف بنفسك",
    "review.recordClass": "سجّل هذا التصنيف",
    "review.noEvidenceForClass": "لا توجد أدلة مسجلة لهذا المتغير يُبنى عليها التصنيف.",
    "review.classRecorded": "سُجل التصنيف. اعتمده أدناه عندما تكون جاهزاً.",
    "review.condition": "المرض الذي يُبلَّغ عن المتغير بسببه",
    "review.conditionPlaceholder": "مثال: متلازمة بوهرينغ-أوبيتز",
    "review.conditionId": "رقم OMIM أو MONDO",
    "review.conditionInheritance": "نمط وراثة المرض",
    "review.reportText": "التفسير المطبوع في التقرير",
    "review.reportTextPlaceholder": "تأثير المتغير وملاءمته للمريض والاستنتاج. عند تركه فارغاً يُطبع سبب الاعتماد.",
    "review.recommendation": "التوصية المطبوعة في التقرير",
    "review.recommendationPlaceholder": "مثال: استشارة وراثية؛ فحص الوالدين",
    "review.conditionMissing": "اكتب المرض: يجب أن يذكر تقرير المتغير الممرض اسم المرض.",
    "quality.checkAgain": "سُجلت قيم جودة جديدة بعد آخر فحص. تحقق من البوابة مرة أخرى بالزر الموجود تحت «تغيير القيم».",
    "quality.identityDone": "اكتمل فحص هوية العينات. افحص بوابة الجودة مرة أخرى.",
    "quality.assayAttached": "أُرفق ملف جودة الفحص.",
    "quality.numbersOnly": "اكتب أرقاماً فقط.",
    "quality.chooseAssay": "اختر ملف جودة",
    "quality.attachAssay": "استخدم هذا الملف",
    "quality.createAssay": "أنشئ ملف جودة الفحص أولاً",
    "quality.saveAndAssess": "احفظ القيم وافحص بوابة الجودة",
    "quality.otherMetric": "تسجيل قياس آخر",
    "quality.noCoverageYet": "لم تُستورد التغطية بعد: الفجوات غير معروفة",
    "assays.whoMayEdit": "يمكن لمدير المختبر أو المسؤول فقط إضافة ملف.",
    "assays.startHelp": "هذه قيم بداية شائعة. استبدلها بالحدود الواردة في تحقق مختبرك.",
    "review.noCriterionYet": "لا يوجد معيار مستوفى بعد",
    "review.asideChoose": "اختيار",
    "review.asideRefused": "يشير هذا المتغير إلى مرض أو هو قيد المراجعة، ويحتاج إلى قرار خاص به.",
    "review.asideTitle": "نُظر فيه ولن يُدرج في التقرير",
    "review.asideHelp": "يحتاج كل متغير مرشح إلى قرار قبل التقرير. صنّف ما قد يفسّر حالة المريض، وأغلق البقية هنا مع ذكر السبب. يذكر التقرير عدد المتغيرات التي نُظر فيها.",
    "review.asideReason": "السبب",
    "review.asideNote": "ملاحظة (مطلوبة لإغلاق الكل دفعة واحدة)",
    "review.asideChosen": "إغلاق المختار",
    "review.asideAll": "إغلاق كل البقية",
    "review.asideAllNeedsReason": "اكتب ملاحظة أولاً",
    "review.asideList": "مغلق ولن يُدرج في التقرير",
    "review.asideBack": "إعادة الفتح",
    "review.asideDone": "أُغلق دون إدراجه في التقرير.",
    "review.asideUndone": "أُعيد فتح المتغير.",
    "review.aside.PHENOTYPE_DOES_NOT_FIT": "لا يوافق علامات المريض",
    "review.aside.INHERITANCE_DOES_NOT_FIT": "لا يوافق نمط الوراثة",
    "review.aside.NOT_ENOUGH_EVIDENCE": "أدلة غير كافية",
    "review.aside.LIKELY_NOT_DISEASE_CAUSING": "من غير المرجح أن يسبب مرضاً",
    "review.aside.TECHNICAL_ARTEFACT": "خطأ تقني",
    "review.aside.OTHER": "أخرى",
    "review.dismiss": "إغلاق الرسالة",
    "review.editFamily": "تعديل أفراد العائلة في تبويب العائلة",
    "review.criteria.counting": "محسوب الآن",
    "review.criteria.judgement": "يحتاج إلى حكمك",
    "review.criteria.notMet": "غير مستوفى أو غير منطبق",
    "review.none": "لا توجد متغيرات مرشحة للمراجعة",
    "review.refreshHelp": "لا يوجد متغير مصنف بعد. اختر أحد المتغيرات أدناه لتقرر معاييره وتصنيفه.",
    "review.select": "اختر متغيرًا",
    "review.dossier": "سيظهر ملف المراجعة السريرية هنا.",
    "review.clinicalClassification": "التصنيف السريري",
    "review.build": "إصدار الجينوم",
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
    "review.phenotypeMatchUnvalidated": "تداخل المصطلحات سياق للمراجعة فقط وليس درجة تشخيصية.",
    "review.phenotypeMatchNoTerms": "لا تتطابق مصطلحات النمط الظاهري للمريض مع توصيفات المرض.",
    "review.hpoaAssertions": "تأكيدات HPO للنمط الظاهري المرتبط بالمرض",
    "review.hpoaDisease": "معرّف المرض",
    "review.hpoaNot": "منفي صراحةً (NOT)",
    "review.hpoaReported": "مذكور في المصدر",
    "review.hpoaEvidence": "رمز الدليل",
    "review.hpoaFrequency": "التواتر كما ورد في المصدر",
    "review.hpoaOnset": "بداية الظهور",
    "review.hpoaSex": "السياق الجنسي",
    "review.hpoaReviewOnly": "تأكيدات المصدر للمراجعة وليست درجة تشخيصية.",
    "review.hpoaPatientComparison": "سياق النمط الظاهري للمريض والمرض",
    "review.hpoaPatientComparisonMethod": "طريقة المقارنة",
    "review.hpoaOntologyRelease": "إصدار HPO المثبت",
    "review.hpoaPresentVsNot": "تتداخل ملاحظة موجودة لدى المريض مع تأكيد NOT في المصدر",
    "review.hpoaPresentVsZeroFrequency": "تتداخل ملاحظة موجودة لدى المريض مع رصد تواتر صفري في المصدر",
    "review.hpoaPresentVsNotAndFrequency": "تتداخل ملاحظة موجودة لدى المريض مع تأكيد NOT وسياق التواتر",
    "review.hpoaPresentVsHpoExcluded": "تتداخل ملاحظة موجودة لدى المريض مع فئة التواتر المستبعد في HPO (0٪)",
    "review.hpoaPresentVsZeroPercent": "تتداخل ملاحظة موجودة لدى المريض مع تواتر مصدر مقداره 0٪",
    "review.hpoaPresentVsZeroOfN": "سمة موجودة مقابل تكرار 0/N في المجموعة",
    "review.hpoaZeroFrequencyCaveat": "التكرار الصفري ليس تأكيد نفي من المصدر؛ احتفظ بالمقام.",
    "review.hpoaAbsentVsReported": "تتداخل ملاحظة مصنفة كغائبة مع سمة موصوفة للمرض",
    "review.hpoaPatientTerm": "مصطلح المريض",
    "review.hpoaSourceTerm": "مصطلح المصدر",
    "review.hpoaQualifier": "محدد المصدر",
    "review.hpoaComparisonReviewOnly": "تعارضات محتملة للمراجعة وليست استنتاجات تشخيصية.",
    "review.hpoaContradictoryPatientTerms": "مصطلحات المريض ذات الحالات المسجلة المتعارضة",
    "review.hpoaUnresolvedPatientTerms": "مصطلحات HPO للمريض التي لم يحلها إصدار الأنطولوجيا المثبت",
    "review.hpoaUnresolvedSourceTerms": "مصطلحات HPO المصدر التي لم يحلها إصدار الأنطولوجيا المثبت",
    "review.hpoaNonPhenotypicSkipped": "تأكيدات HPOA غير الظاهرية التي تم تجاوزها",
    "review.provenance": "مصدر هذه المعلومة",
    "review.resourceId": "معرّف المورد",
    "review.requestDigest": "بصمة الطلب المرسل",
    "review.responseDigest": "بصمة الإجابة المستلمة",
    "review.sourceRecord": "سجل المصدر",
    "review.geneDiseaseNone": "لا توجد أدلة سياقية مرفقة لعلاقة الجين بالمرض.",
    "review.inheritance": "الوراثة، شجرة النسب، والتشارك",
    "review.family": "بنية الأسرة",
    "review.familyHelp": "أفراد العائلة والعلاقات.",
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
    "review.inheritanceHelp": "مسجلة للمراجعة؛ لا يُشتق معيار ACMG تلقائياً.",
    "review.assessModels": "تسجيل للمراجعة",
    "review.noModel": "لم يتم تسجيل تقييم للنموذج.",
    "review.context": "سياق المتغير والسكان والجوانب التقنية",
    "review.variant": "المتغير",
    "review.gene": "الجين",
    "review.transcriptSelection": "اختيار النسخة الجينية",
    "review.transcriptConsequences": "تأثيرات النسخ الجينية",
    "review.annotationOptions": "خيارات التعليق الجيني",
    "review.annotationResponseHash": "بصمة التعليق الجينومي",
    "review.population": "ملاحظات السكان",
    "review.populationNone": "لا توجد ملاحظات سكانية.",
    "review.qc": "ضبط الجودة التقني",
    "review.qcNone": "لم يقدم برنامج استدعاء المتغيرات قيم جودة لهذا المتغير.",
    "review.assay": "بوابة الفحص والجودة التقنية",
    "review.assayProfile": "ملف الفحص",
    "review.assayHelp": "تأتي عتبات الجودة من ملف الفحص المعيّن.",
    "review.profile": "الملف",
    "review.version": "الإصدار",
    "review.qcGate": "بوابة ضبط الجودة",
    "review.qcReassessmentRequired": "تغيرت الجودة؛ يلزم إعادة التقييم قبل الاعتماد.",
    "review.qcObsNone": "لم تُسجل ملاحظات ضبط جودة تقنية لهذا التحليل.",
    "review.qcPolicyRequired": "تُقيَّم البوابة مقابل ملف الفحص؛ القيم المفقودة تبقى غير متاحة.",
    "review.qcMetricName": "اسم مقياس ضبط الجودة",
    "review.qcMetricValue": "قيمة مقياس ضبط الجودة (اتركها فارغة إن لم تتوفر)",
    "review.qcValueUnavailable": "غير متاح",
    "review.qcUnit": "الوحدة",
    "review.qcSourceVersion": "إصدار المصدر أو السياسة",
    "review.qcSourceArtifact": "الملف المصدر (اختياري)",
    "review.qcNoArtifact": "لم يُختر ملف",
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
    "review.caseWriteRoleHelp": "يتطلب صلاحية الكتابة على الحالة.",
    "review.signatoryRoleHelp": "تتطلب قرارات النتائج الثانوية دور موقّع مختبري مخول.",
    "review.evidence": "ClinVar / ClinGen / الأدبيات / الوظائف",
    "review.evidenceNone": "لا توجد أدلة أدبية أو وظيفية مرفقة.",
    "review.acmg": "التقييم البشري لـ ACMG / ClinGen",
    "review.linkEvidence": "ربط الأدلة الداعمة/المتعارضة",
    "review.selectStrength": "اختر قوة المعيار",
    "review.strengthRequired": "اختر قوة المعيار صراحةً قبل قبوله أو تعديله.",
    "review.evidenceRequired": "اربط سجل دليل واحداً على الأقل.",
    "review.accept": "قبول",
    "review.modify": "تعديل",
    "review.reject": "رفض",
    "review.criteriaNone": "لا توجد معايير ACMG مسجلة.",
    "review.relevance": "الصلة السريرية، التأكيد، والمتابعة",
    "review.reportabilityNone": "لم يتم إنشاء قرار لقابلية الإبلاغ.",
    "review.confirmation": "التأكيد بوسيلة مستقلة",
    "review.confirmationHelp": "التأكيدات المطلوبة تمنع إصدار التقرير حتى تكتمل أو يُعفى منها.",
    "review.confirmationReviewRoleHelp": "يتطلب دور المراجع السريري.",
    "review.confirmationRequired": "التأكيد مطلوب",
    "review.saveConfirmation": "حفظ التأكيد",
    "review.followup": "خطة المتابعة",
    "review.followupNone": "لم تُسجل إجراءات متابعة خاصة بالمتغير.",
    "review.addFollowup": "إضافة متابعة",
    "review.secondary": "حوكمة النتائج الثانوية",
    "review.secondaryHelp": "تخضع لسياسة المختبر للنتائج الثانوية.",
    "review.current": "الحالي",
    "review.saveDecision": "حفظ القرار",
    "review.signout": "بوابة الاعتماد النهائي وسجل التدقيق",
    "review.signoutHelp": "يتطلب إنهاء التقرير تصنيفات وقرارات قابلية إبلاغ نهائية.",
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
    "session.unavailable": "تعذر التحقق من صلاحية المختبر. بيانات الحالات مخفية حتى استعادة الاتصال.",
    "session.retry": "إعادة التحقق من الصلاحية",
    "development.notice": "وضع التطوير: إعدادات Firebase غير موجودة.",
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
    "dashboard.recentCasesHint": "افتح حالة لعرض الملفات والتحليلات والتقارير والسجل.",
    "dashboard.viewAllCases": "عرض جميع الحالات",
    "dashboard.lastUpdated": "آخر تحديث",
    "dashboard.createCase": "إنشاء حالة",
    "dashboard.attention": "المتابعة",
    "dashboard.notifications": "الإشعارات",
    "dashboard.unread": "غير مقروء",
    "dashboard.noNotifications": "لا توجد إشعارات متاحة.",
    "dashboard.openNotification": "فتح",
    "dashboard.markRead": "تحديد كمقروء",
    "dashboard.notificationsPreviewLimit": "أحدث ثمانية تنبيهات.",
    "dashboard.infrastructure": "البنية التحتية",
    "dashboard.capacityUnavailable": "بيانات التخزين غير متاحة",
    "dashboard.capacityUnavailableHint": "مقاييس السعة غير متاحة. تحقق من حالة النشر.",
    "dashboard.storageNotWritable": "غير قابل للكتابة",
    "dashboard.caseDataUnavailable": "قائمة الحالات غير متاحة",
    "dashboard.notificationDataUnavailable": "الإشعارات غير متاحة",
    "dashboard.actionFailed": "فشل الإجراء",
    "dashboard.cases.title": "الحالات",
    "dashboard.cases.body": "استقبال الحالات وسجل التحليلات.",
    "dashboard.cases.link": "فتح الحالات ←",
    "dashboard.variant.title": "خدمة المتغيرات",
    "dashboard.variant.body": "التحليل والمراجعة والتقارير والتدقيق.",
    "dashboard.variant.link": "فتح مساحة العمل ←",
    "dashboard.review.title": "المراجعة السريرية",
    "dashboard.review.body": "قائمة تفسير مرتبة حسب الأولوية مع مراجعة ACMG.",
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
    "settings.serverControlled": "تُدار البيانات المرجعية وخطوات التحليل في صفحة البيانات المرجعية.",
    "settings.activeContext": "السياق النشط",
    "settings.browserContext": "سياق سير العمل في المتصفح",
    "settings.caseId": "معرّف الحالة",
    "settings.analysisId": "معرّف التحليل",
    "settings.contextNote": "تُحدَّث عند اختيار حالة.",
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
    "public.pricing.trialBody": "جرّب SIRALOOM في مختبرك، على خادمك وبملفاتك. لا تغادر أي بيانات مختبرك.",
    "public.pricing.trialCta": "اطلب تجربة",
    "public.pricing.labTitle": "المختبر",
    "public.pricing.labBody": "للمختبرات التي تنتقل من التقييم إلى سير عمل تشغيلي لتفسير المتغيرات مع وصول مؤسسي وعمل منضبط على الحالات.",
    "public.pricing.labCta": "تحدث معنا",
    "public.pricing.enterpriseTitle": "المؤسسات / النشر المحلي",
    "public.pricing.enterpriseBody": "للمؤسسات التي تتطلب نشراً مؤسسياً أو بنية تحتية محكومة أو نموذج تشغيل محلي.",
    "public.pricing.enterpriseCta": "اتصل بـ SIRALOOM",
    "public.pricing.note": "تعتمد الأسعار وشروط النشر على نموذج الخدمة المختار ومتطلبات البنية التحتية ونطاق المؤسسة.",
    "auth.local.body": "سجّل الدخول بالحساب الذي أصدره مسؤول المختبر.",
    "auth.local.help": "هل نسيت كلمة المرور أو تم قفل حسابك؟ تواصل مع مسؤول SIRALOOM.",
    "auth.oidc.body": "يستخدم نظام SIRALOOM هذا تسجيل الدخول الموحّد الخاص بمؤسستك.",
    "auth.oidc.signIn": "تسجيل الدخول عبر مؤسستك",
    "setup.eyebrow": "إعداد النظام",
    "setup.title": "إعداد نظام SIRALOOM",
    "setup.body": "أنشئ المختبر ومسؤوله الأول.",
    "setup.organization": "اسم المختبر أو المؤسسة",
    "setup.displayName": "اسمك",
    "setup.confirmPassword": "تأكيد كلمة المرور",
    "setup.passwordPolicy": "استخدم {n} أحرف على الأقل تجمع ثلاثة مما يلي: أحرف صغيرة وكبيرة وأرقام ورموز.",
    "setup.passwordMismatch": "كلمتا المرور غير متطابقتين.",
    "setup.failed": "تعذّر إكمال الإعداد.",
    "setup.create": "إنشاء المختبر والمسؤول",
    "setup.completeTitle": "اكتمل الإعداد",
    "setup.completeBody": "يوجد مختبر بالفعل. سجّل الدخول أو اطلب دعوة.",
    "invite.local.body": "أدخل البريد المدعو وعيّن كلمة مرور.",
    "review.pointsTitle": "نقاط أدلة ACMG/AMP",
    "review.pointsTotal": "المجموع",
    "review.pointsPathogenic": "ممرض",
    "review.pointsBenign": "حميد",
    "review.pointsStandalone": "BA1 حميد مستقل",
    "review.pointsScale": "Tavtigian 2020: ممرض ≥10 · مرجح الإمراض 6–9 · غير محدد 0–5 · مرجح الحميدية −1 إلى −6 · حميد ≤−7",
    "review.ruleSet": "مجموعة القواعد",
    "review.ruleSetBaseline": "ACMG/AMP 2015 + توصيات ClinGen SVI",
    "nav.triage": "فرز المتغيرات",
    "triage.kicker": "تحديد الأولويات",
    "triage.title": "فرز المتغيرات",
    "triage.lead": "مرشحات ومستويات حسب نمط الوراثة. لا يصنف الفرز المتغيرات ولا يحذفها.",
    "triage.noAnalysis": "لم يُجرَ أي تحليل لهذه الحالة.",
    "triage.failed": "تعذر إكمال الفرز.",
    "triage.model": "نمط الوراثة",
    "triage.model.ANY": "أي نمط",
    "triage.model.AUTOSOMAL_DOMINANT": "جسمي سائد",
    "triage.model.AUTOSOMAL_RECESSIVE": "جسمي متنحٍ (بما في ذلك متغاير الزيجوت المركب المحتمل)",
    "triage.model.X_LINKED": "مرتبط بالكروموسوم X",
    "triage.panel": "لوحة الجينات (مفصولة بفواصل؛ فارغ = كل الجينات)",
    "triage.maxAf": "أقصى تكرار في المجتمع",
    "triage.maxAfDefault": "القيمة الافتراضية للمختبر",
    "triage.lowImpact": "تضمين العواقب منخفضة التأثير",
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
    "specs.title": "مجموعة القواعد",
    "specs.lead": "الأرقام والقواعد التي يصنف بها مختبركم، ولكل منها مصدره المنشور.",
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
    "specs.invalidJson": "يجب أن تكون الفترات وبيانات المعايرة بصيغة JSON صحيحة.",
    "specs.generalInstalled": "تم تثبيت مواصفة ACMG/AMP العامة. اضبط معاييرها مع الاستشهادات ثم اعتمدها للأتمتة.",
    "specs.generalExists": "مواصفة ACMG/AMP العامة مثبتة بالفعل.",
    "specs.generalHelp": "يمكن تقييم الجينات التي لا توجد لها مواصفة من لجنة خبراء ClinGen بمعايير ACMG/AMP العامة كما حدّثها فريق ClinGen SVI (BA1 وPM2_Supporting وفترات REVEL المعايرة لـ PP3/BP4). لا تُستخدم إلا بعد أن يضبطها مدير المختبر ويعتمدها.",
    "specs.installGeneral": "تثبيت مواصفة ACMG/AMP العامة مع توصيات ClinGen SVI",
    "specs.allOtherGenes": "جميع الجينات التي لا توجد لها مواصفة خاصة",
    "specs.reapproveReason": "سبب الاعتماد",
    "specs.reapprovalRequired": "غير معتمدة للتقييم الآلي.",
    "specs.approved": "معتمدة للأتمتة",
    "specs.select": "فتح",
    "specs.none": "لا توجد مواصفات ClinGen مستوردة.",
    "panels.title": "لوحات الجينات",
    "panels.lead": "لوحات جينات ذات نسخ من PanelApp أو تعريفات المختبر.",
    "panels.importTitle": "الاستيراد من PanelApp",
    "panels.source": "المصدر",
    "panels.panelId": "معرّف لوحة PanelApp",
    "panels.version": "الإصدار",
    "panels.latest": "الأحدث",
    "panels.offlineFile": "دون إنترنت: ملف مُصدَّر من PanelApp (اختياري)",
    "panels.import": "استيراد اللوحة",
    "panels.labTitle": "لوحة المختبر",
    "panels.name": "الاسم",
    "panels.genes": "الجينات",
    "panels.create": "إنشاء اللوحة",
    "panels.library": "مكتبة اللوحات",
    "panels.greenGenes": "جينات خضراء",
    "panels.selected": "مختارة للحالة",
    "panels.useForCase": "استخدام للحالة الحالية",
    "triage.panelOverride": "قائمة جينات بديلة",
    "triage.runPrioritisation": "تشغيل Exomiser",
    "triage.prioritisationQueued": "ترتيب الأولويات قيد التشغيل. تُحدَّث القائمة عند انتهائه، ويمكنك مغادرة هذه الصفحة.",
    "triage.prioritisation": "ترتيب الأولويات حسب النمط الظاهري",
    "triage.noPrioritisation": "لا توجد أولوية حسب النمط الظاهري؛ الترتيب حسب المستوى والتأثير والندرة.",
    "triage.col.phenotype": "ترتيب النمط الظاهري",
    "triage.combined": "المجمّع",
    "triage.phenotypeScore": "النمط الظاهري",
    "nav.quality": "الجودة والتغطية",
    "nav.reanalysis": "صندوق إعادة التحليل",
    "nav.pedigree": "شجرة العائلة",
    "quality.kicker": "الجودة التقنية",
    "quality.title": "الجودة والتغطية",
    "quality.lead": "بوابة جودة التحليل وتغطية جينات اللوحة.",
    "quality.gate": "بوابة الجودة",
    "quality.noAssessment": "لا يوجد تقييم جودة مسجل بعد.",
    "quality.observations": "الملاحظات",
    "quality.coverageImport": "استيراد التغطية لكل جين",
    "quality.coverageHelp": "ملف mosdepth --thresholds (PREFIX.thresholds.bed.gz، المناطق مسماة بالجين)، أو جدول: الجين، نسبة القواعد ≥ الحد الأدنى للعمق، متوسط العمق (اختياري)؛ مفصولة بعلامة جدولة أو فاصلة.",
    "quality.minDepth": "الحد الأدنى للعمق",
    "quality.coverageFile": "ملف التغطية",
    "quality.genesRecorded": "جين مسجل",
    "quality.records": "سجلات الملف",
    "quality.recordsHelp": "كل سجل في الملف المُسلَّم وما فعله SIRALOOM به. لا يُحذف شيء دون إظهاره.",
    "quality.recordsTotal": "سجل في الملف",
    "quality.recordsVariants": "متغير جرى تفسيره",
    "quality.recordsAll": "جرى تفسير كل السجلات.",
    "quality.recordKind": "نوع السجل",
    "quality.recordCount": "العدد",
    "quality.recordHandling": "ما الذي يحدث",
    "quality.recordStated": "لا يُفسَّر هنا؛ يلزم بيان قبل التقرير",
    "quality.recordNamed": "لم يُفسَّر؛ مدرج ومذكور في التقرير",
    "quality.recordInfo": "لا يوجد متغير للتفسير؛ يُحسب فقط",
    "quality.recordStatement": "كيف يتعامل المختبر مع هذه السجلات؟",
    "quality.recordStatementPlaceholder": "مثال: تُقيَّم المتغيرات البنيوية وتغيرات عدد النسخ في مسار CNV ضمن تقرير منفصل.",
    "quality.recordStatementSave": "تسجيل البيان",
    "quality.recordStatementSaved": "سُجل البيان. سيذكر التقرير هذه السجلات.",
    "quality.recordStatementRole": "يجب أن يكتب هذا البيان شخص مخوّل بتوقيع التقارير.",
    "quality.recordStatementDone": "بيان المختبر",
    "quality.recordShow": "عرض السجلات",
    "quality.kind_STRUCTURAL": "متغيرات بنيوية",
    "quality.kind_COPY_NUMBER": "تغيرات عدد النسخ",
    "quality.kind_REPEAT_EXPANSION": "توسعات التكرار",
    "quality.kind_MITOCHONDRIAL": "متغيرات الميتوكوندريا",
    "quality.kind_GVCF_UNRESOLVED": "مواقع gVCF دون أليل بديل واضح",
    "quality.kind_SPANNING_UNRESOLVED": "سجلات النجمة (*) التي لا يوجد حذفها في الملف",
    "quality.kind_SYMBOLIC_BESIDE": "أليلات رمزية مكتوبة بجانب متغير (جرى تفسير المتغير نفسه)",
    "quality.kind_TELOMERE": "إحداثيات التيلومير",
    "quality.kind_TELOMERE_AFTER": "مواقع بعد نهاية الكروموسوم",
    "quality.kind_NON_PRIMARY": "تسلسلات خارج الكروموسومات الرئيسية",
    "quality.kind_REFERENCE_ONLY": "مواقع مطابقة للمرجع",
    "quality.kind_GVCF_REFERENCE_BLOCKS": "كتل gVCF مطابقة للمرجع",
    "quality.kind_UNREADABLE": "سجلات غير قابلة للقراءة",
    "quality.kind_NOT_ANNOTATED": "سجلات رفضتها أداة الشرح",
    "quality.coverageGaps": "فجوات التغطية في الجينات ضمن النطاق",
    "quality.threshold": "الحد",
    "quality.noPanel": "لم تُختر لوحة: كل الجينات المبلغ عنها ضمن النطاق",
    "family.kicker": "06ب · أدلة العائلة وفق ClinGen",
    "family.title": "حاسبة نقاط الطفرات المستجدة والتموضع المتقابل",
    "family.denovoHelp": "نقاط ClinGen SVI PS2/PM6 v1.1. 0.5 داعم · 1 متوسط · 2 قوي · 4 قوي جداً.",
    "pedigree.edit": "تصحيح",
    "pedigree.remove": "إزالة",
    "pedigree.removed": "تمت الإزالة.",
    "pedigree.removeQuestion": "هل تريد الإزالة من هذه العائلة؟",
    "pedigree.saveMember": "حفظ التغييرات",
    "pedigree.cancelEdit": "إلغاء",
    "pedigree.genotypes": "الأنماط الجينية للأقارب",
    "pedigree.genotypesHelp": "تُقرأ من ملف VCF العائلي عند انتهاء التحليل. أعد قراءتها بعد تغيير أفراد العائلة أو عيناتهم.",
    "pedigree.genotypesRead": "الأنماط الجينية مسجلة لـ",
    "pedigree.genotypesCandidates": "المتغيرات المرشحة فقط",
    "pedigree.genotypesMissing": "غير موجود في ملف VCF",
    "pedigree.genotypesNotRun": "لم تُقرأ بعد.",
    "pedigree.genotypesReading": "جارٍ القراءة…",
    "pedigree.genotypesReadButton": "قراءة الأنماط الجينية من ملف VCF",
    "pedigree.genotypesSlow": "ما زالت القراءة جارية. افتح هذه الصفحة مجدداً بعد دقائق.",
    "triage.prioritisationDone": "اكتمل ترتيب الأولويات حسب النمط الظاهري وتم تحديث القائمة أدناه.",
    "triage.prioritisationFailed": "فشل ترتيب الأولويات حسب النمط الظاهري",
    "triage.prioritisationRunning": "Exomiser قيد التشغيل…",
    "triage.col.origin": "مصدر الوراثة",
    "triage.inTrans": "متقابل",
    "triage.mother": "الأم",
    "triage.noCall": "متغيرات نادرة في العائلة ليس للمريض نمط جيني فيها، ولا تُعرض كنتائج.",
    "triage.father": "الأب",
    "triage.origin.MATERNAL": "الأم",
    "triage.origin.PATERNAL": "الأب",
    "triage.origin.DE_NOVO_CANDIDATE": "طفرة مستجدة محتملة",
    "triage.origin.AMBIGUOUS": "كلا الوالدين",
    "triage.origin.UNKNOWN": "غير معروف",
    "triage.origin.MATERNAL_ONE_PARENT_TESTED": "الأم (لا يوجد نمط جيني للأب)",
    "triage.origin.PATERNAL_ONE_PARENT_TESTED": "الأب (لا يوجد نمط جيني للأم)",
    "family.segTitle": "حاسبة التشارك العائلي (PP1 / BS4)",
    "family.segHelp": "وراثة سائدة وفق Jarvik & Browning 2016: ثلاثة انقسامات داعم · خمسة متوسط · سبعة قوي. تُملأ من الأنماط الجينية المسجلة؛ راجعها مع شجرة النسب.",
    "family.segNone": "لا يوجد قريب له نمط جيني لهذا المتغير وحالة إصابة معروفة.",
    "family.segAffected": "مصاب",
    "family.segCarrier": "يحمل المتغير",
    "family.segObligate": "حامل حتمي",
    "family.segMeioses": "انقسامات مفيدة",
    "family.pm3Help": "نقاط ClinGen SVI PM3 v1.0. 0.5 داعم · 1 متوسط · 2 قوي · 4 قوي جداً.",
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
    "quality.identityHelp": "يتحقق من تطابق الجنس الجيني مع الجنس المسجل، وفي حالة العائلة من توافق أنماط الطفل الجينية مع الوالدين.",
    "quality.maxTrioError": "أقصى معدل خطأ للثلاثي",
    "quality.maxHetOutlier": "أقصى نسبة متغايرة خارج 0.3-0.7",
    "quality.maxHomAltLow": "أقصى نسبة متماثلة بديلة تحت 0.9",
    "quality.runIdentity": "تشغيل الفحوص",
    "quality.identityQueued": "جارٍ فحص هوية العينات.",
    "quality.sample": "العينة",
    "quality.recordedSex": "الجنس المسجل",
    "quality.inferredSex": "الجنس الوراثي",
    "quality.xSites": "مواقع X",
    "quality.status": "الحالة",
    "quality.noIdentity": "لم تُجرَ فحوص هوية العينة لهذا التحليل.",
    "quality.trio": "الثلاثي",
    "quality.alleleBalance": "فحص التلوث (المتغايرة خارج 0.3–0.7 / المتماثلة أقل من 0.9)",
    "quality.identityMatch": "بصمة الطراز الجيني مقارنة بحالات المختبر الأخرى",
    "quality.identityMatchWarn": "الطراز الجيني نفسه لعينة في:",
    "quality.alleleBalanceWarn": "توازن الأليلات منحرف؛ قد تكون العينة ملوثة أو مختلطة. أكّد ذلك بتقدير المختبر على مستوى القراءات قبل إصدار التقرير.",
    "quality.mendelianErrors": "أخطاء مندلية",
    "quality.genesWithCoverage": "جين بتغطية",
    "quality.meanDepth": "متوسط العمق",
    "quality.noGaps": "لا يوجد جين أقل من الحد",
    "quality.notReported": "لم يُبلغ عن تغطية",
    "quality.reportNote": "تُدرج هذه الفجوات في قيود التقرير.",
    "reanalysis.kicker": "إعادة التحليل",
    "reanalysis.title": "صندوق إعادة التحليل",
    "reanalysis.lead": "الحالات المتأثرة بإصدارات موارد أو معلومات سريرية جديدة.",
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
    "pedigree.lead": "البنية العائلية للوراثة والانعزال.",
    "pedigree.noCase": "اختر حالة أولاً.",
    "pedigree.none": "لا يوجد أفراد عائلة مسجلون.",
    "pedigree.legend": "مربع ذكر · دائرة أنثى · معين جنس غير معروف · ممتلئ مصاب · مخطط حالة غير معروفة · سهم الحالة الدالة · ✓ أُخذت عينة",
    "auth.workspaceContext": "مساحة عمل المختبر الجينومي",
    "auth.secure": "الوصول الآمن",
    "auth.login.title": "تسجيل الدخول",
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
    "auth.accessRestricted": "الحساب غير مخوّل لمساحة عمل SIRALOOM.",
    "auth.sessionUnavailable": "تعذر التحقق من الصلاحية. سجّل الدخول مجدداً.",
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
    "onboarding.orgBody": "تُنشأ مؤسستك وتكون أنت المسؤول.",
    "onboarding.labName": "اسم المختبر",
    "onboarding.optional": "اختياري",
    "onboarding.verifyBody": "تحقق من بريدك الإلكتروني للمتابعة.",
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
    "onboarding.notVerified": "البريد الإلكتروني غير متحقق منه.",
    "onboarding.createFailed": "تعذر إنشاء مساحة عمل SIRALOOM.",
    "invite.checking": "جارٍ التحقق من الدعوة…",
    "invite.firebaseMissing": "لم تتم تهيئة مصادقة Firebase لهذا النشر.",
    "invite.unavailable": "الدعوة غير متاحة",
    "invite.eyebrow": "الوصول إلى مؤسسة SIRALOOM",
    "invite.title": "قبول دعوة المختبر",
    "invite.description": "تُقبل فقط من عنوان البريد المدعو.",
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
    "workspace.title": "مساحة تفسير المتغيرات",
    "workspace.lead": "تقدم التحليل وأدلة المتغيرات وبوابات المراجعة والتقارير.",
    "workspace.startCase": "بدء حالة",
    "workspace.caseIdentifier": "معرّف الحالة",
    "workspace.clinicalIndication": "الداعي السريري",
    "workspace.registerSpecimen": "تسجيل العينة",
    "workspace.vcfIntake": "إدخال VCF",
    "workspace.selectSpecimen": "اختر عينة مسجلة…",
    "workspace.vcfSpecimenOptional": "العينة لهذا الملف (اختيارية لملفات المواقع فقط)",
    "workspace.inputPersisted": "يُحفظ الملف قبل بدء التحليل.",
    "workspace.registerInput": "تسجيل الإدخال",
    "workspace.startAnalysis": "بدء التحليل",
    "workspace.durableWorkflow": "سير العمل",
    "patient.title": "المريض وطلب الفحص",
    "patient.complete": "مكتمل لإصدار التقرير",
    "patient.incomplete": "مطلوب معرّفان والطبيب الطالب",
    "patient.full_name": "الاسم الكامل للمريض",
    "patient.date_of_birth": "تاريخ الميلاد",
    "patient.sex": "الجنس",
    "patient.medical_record_number": "رقم السجل الطبي",
    "patient.ordering_clinician": "الطبيب الطالب",
    "patient.ordering_institution": "الجهة الطالبة",
    "patient.requisition_id": "رقم الطلب",
    "patient.save": "حفظ",
    "patient.saved": "تم حفظ بيانات المريض والطلب.",
    "variants.gnomadQcFailed": "مرشح gnomAD",
    "variants.gnomadQcFailedHelp": "فشل الموقع في مرشحات جودة gnomAD؛ لا يُستخدم تكراره دليلاً ولا لاستبعاد المتغير.",
    "policies.independence": "المراجعة المستقلة",
    "policies.independenceDefault": "الافتراضي: يجوز للشخص نفسه الاعتماد والتوقيع",
    "policies.independentApproval": "اعتماد التصنيف من شخص غير مقترحه",
    "policies.independentSignout": "اعتماد التقرير من شخص غير معدّه",
    "policies.approveIndependence": "اعتماد سياسة المراجعة",
    "policies.diseaseContext": "مواصفة ClinGen عندما لا تحدد الحالة مرضًا",
    "policies.diseaseContextDefault": "الافتراضي: لا تُستخدم مواصفة لجنة الخبراء المحددة بمرض إلا عندما تحدد الحالة ذلك المرض.",
    "policies.diseaseContextMode": "السياسة",
    "policies.diseaseRequire": "يجب أن تحدد الحالة المرض",
    "policies.diseaseAssume": "استخدام مواصفة لجنة الخبراء الوحيدة للجين ونطاقها المرضي (تُسجَّل كافتراض ويؤكدها المراجع)",
    "policies.approveDiseaseContext": "اعتماد سياسة سياق المرض",
    "policies.lofTitle": "فقدان الوظيفة كآلية للمرض (PVS1)",
    "policies.lofDefault": "لا توجد جينات معتمدة: وفق المواصفة العامة يبقى PVS1 للمراجع.",
    "policies.lofGenes": "جينات",
    "policies.lofFile": "قائمة الجينات: ملف ClinGen باسم ClinGen_gene_curation_list_GRCh38.tsv أو قائمتك (JSON)",
    "policies.lofLoaded": "حُمّلت {count} جينات للمراجعة.",
    "policies.approveLof": "اعتماد قائمة جينات فقدان الوظيفة",
    "resources.supersedeConfirm": "تفعيل هذا المورد واستبدال المورد المفعّل حاليًا؟ تحتفظ التحليلات المنجزة بالمورد الذي استخدمته.",
    "readiness.title": "جاهزية النظام",
    "readiness.intro": "كل ما يعتمد عليه التحليل، يُفحص يومياً وقبل كل تحليل وإعادة تحليل. لا يُدرج أي تحليل في قائمة الانتظار ما دام عنصر مطلوب غير جاهز.",
    "readiness.run": "تشغيل الفحص الآن",
    "readiness.running": "جارٍ الفحص…",
    "readiness.loadFailed": "تعذر تشغيل فحص الجاهزية",
    "readiness.status.READY": "جاهز",
    "readiness.status.READY_WITH_WARNINGS": "جاهز مع تنبيهات",
    "readiness.status.NOT_READY": "غير جاهز",
    "readiness.counts": "{pass} ناجح · {warn} تنبيهات · {fail} فاشل",
    "readiness.checkedAt": "آخر فحص",
    "readiness.showPassing": "إظهار الفحوص الناجحة",
    "readiness.allPass": "نجحت جميع الفحوص.",
    "readiness.check.PASS": "ناجح",
    "readiness.check.WARN": "تنبيه",
    "readiness.check.FAIL": "فاشل",
    "readiness.fix": "طريقة الإصلاح",
    "cutoffs.title": "حدود التكرار لدى لجان الخبراء",
    "cutoffs.intro": "استخرج SIRALOOM حد PM2 وBA1 وBS1 لكل لجنة من الجملة المنشورة المعروضة بجانبه. لا يُستخدم أي حد حتى تحدده وتعتمده. القواعد المكتوبة كعدد أليلات تبقى للمراجع.",
    "cutoffs.counts": "{proposed} جاهزة للاعتماد · {choose} تحتاج اختيارك · {manual} تبقى يدوية",
    "cutoffs.selectProposed": "تحديد كل المقترحات الجاهزة",
    "cutoffs.criterion": "المعيار",
    "cutoffs.value": "الحد المقترح",
    "cutoffs.source": "الجملة المنشورة",
    "cutoffs.notFrequency": "مذكور كعدد أليلات أو غياب: يطبقه المراجع",
    "cutoffs.cannotCite": "لا يمكن الاستشهاد به حرفياً",
    "cutoffs.reason": "سبب الاعتماد",
    "cutoffs.reference": "مرجع التحقق",
    "cutoffs.policyReference": "إجراء التشغيل للحد الأدنى لعدد الأليلات المحدد من المختبر",
    "cutoffs.apply": "اعتماد {n} حدود",
    "cutoffs.applied": "تم ضبط {n} حدود واعتمادها",
    "cutoffs.notApplied": "لم تُطبق",
    "candidates.title": "التشخيص الأكثر احتمالاً",
    "candidates.intro": "الجينات مرتبة للمراجعة عبر الوراثة السائدة والمتنحية والمرتبطة بالكروموسوم X. تظهر كل نقطة من الدرجة مع سببها. هذا يرتب مراجعتك وليس تشخيصاً.",
    "candidates.run": "ترتيب الجينات المرشحة",
    "candidates.none": "لم يجتز أي مرشح الفرز.",
    "candidates.score": "الدرجة",
    "candidates.part.classification": "التصنيف",
    "candidates.part.tier": "المستوى",
    "candidates.part.phenotype": "النمط الظاهري",
    "candidates.part.inheritance": "الوراثة",
    "candidates.part.family": "العائلة",
    "phenotypeIntake.noteSection": "من الملاحظة السريرية",
    "phenotypeIntake.noteHelp": "الصق ملاحظة الإحالة أو العيادة. يجد SIRALOOM مصطلحات HPO المكتوبة فيها (مع تمييز النفي ونتائج الأقارب). لا يُسجل شيء حتى تقبل المصطلح؛ عندها تُحفظ جملته فقط، وليس الملاحظة كاملة.",
    "phenotypeIntake.noteFind": "البحث عن مصطلحات HPO",
    "phenotypeIntake.noteAccept": "قبول",
    "phenotypeIntake.noteAdded": "أُضيف",
    "phenotypeIntake.noteUnavailable": "لا يتوفر إصدار HPO معتمد لهذا المختبر.",
    "triage.col.inHouse": "حالات أخرى في هذا المختبر",
    "reports.clinvarExport": "ملف إرسال ClinVar",
    "reports.clinvarExportHelp": "تصنيفات مختبرك الموقعة بصيغة واجهة إرسال ClinVar؛ راجعها وأرسلها بحساب مؤسستك في ClinVar. لا تتضمن بيانات المرضى.",
    "reports.clinvarExported": "تمت كتابة {n} متغيرات في ملف إرسال ClinVar",
    "reports.clinvarSkipped": "مُستبعدة (دون تصنيف نهائي أو دون HGVS)",
    "work.title": "العمل الجاري",
    "work.unavailable": "ملخص العمل غير متاح",
    "work.target": "الهدف الزمني (أيام)",
    "work.stage.NO_ANALYSIS": "دون تحليل بعد",
    "work.stage.ANALYSING": "قيد التحليل",
    "work.stage.NEEDS_ATTENTION": "يحتاج متابعة",
    "work.stage.IN_REVIEW": "قيد المراجعة",
    "work.stage.AWAITING_SIGN_OUT": "بانتظار التوقيع",
    "work.stage.SIGNED": "موقّع",
    "work.tat": "آخر 90 يوماً: {n} حالات موقعة · الوسيط {median} يوماً · المئين 90 {p90} يوماً · {within}% ضمن الهدف",
    "work.overdue": "حالات مفتوحة تجاوزت الهدف",
    "work.overdueOne": "تجاوز الهدف",
    "work.case": "الحالة",
    "work.stage": "المرحلة",
    "work.age": "مدة الانتظار",
    "work.days": "أيام",
    "reports.signingOut": "جارٍ التوقيع: يتم إنشاء ملف PDF الموقّع وتسجيله. قد يستغرق ذلك دقيقة أثناء تشغيل التحليلات.",
    "integration.title": "التكامل مع نظام المختبر والمستشفى",
    "integration.intro": "تُنشئ الطلبات الواردة من نظام إدارة المختبر أو محرك واجهات المستشفى الحالات تلقائيًا، وتُرسل التقارير الموقّعة إليه. يصادق محرك الواجهات بمفتاح تكامل.",
    "integration.loadFailed": "تعذّر تحميل إعدادات التكامل.",
    "integration.actionFailed": "لم يكتمل الإجراء.",
    "integration.keys": "مفاتيح التكامل",
    "integration.keyName": "الاسم",
    "integration.keyPrefix": "المفتاح",
    "integration.lastUsed": "آخر استخدام",
    "integration.status": "الحالة",
    "integration.revoke": "إلغاء",
    "integration.createKey": "إنشاء مفتاح تكامل",
    "integration.newKey": "مفتاح تكامل جديد",
    "integration.newKeyNote": "انسخه الآن إلى محرك الواجهات. يحتفظ SIRALOOM ببصمته فقط ولا يمكنه عرضه مجددًا.",
    "integration.testCodes": "رموز الفحوص",
    "integration.testCodesNone": "لا توجد رموز فحوص مربوطة: تُرفض الطلبات حتى يربط المختبر رموز فحوصه بملفات التحليل.",
    "integration.testCodesFile": "قائمة رموز الفحوص (ملف من قسم تقنية المعلومات أو دعم SIRALOOM)",
    "integration.codesLoaded": "حُمّلت {count} رموز فحوص للمراجعة.",
    "integration.approveCodes": "اعتماد ربط رموز الفحوص",
    "integration.delivery": "إرسال النتائج",
    "integration.deliveryNone": "لا توجد وجهة للنتائج: لا تُرسل التقارير الموقّعة إلى نظام المختبر.",
    "integration.format": "الصيغة",
    "integration.transport": "طريقة النقل",
    "integration.url": "عنوان الوجهة",
    "integration.host": "المضيف",
    "integration.port": "المنفذ",
    "integration.receivingApp": "التطبيق المستقبِل",
    "integration.receivingFacility": "المنشأة المستقبِلة",
    "integration.includePdf": "إرفاق ملف PDF الموقّع",
    "integration.approveDelivery": "اعتماد إرسال النتائج",
    "integration.log": "سجل الرسائل",
    "integration.logEmpty": "لا توجد رسائل بعد.",
    "integration.time": "الوقت",
    "integration.direction": "الاتجاه",
    "integration.messageType": "الرسالة",
    "integration.order": "الطلب",
    "integration.detail": "التفاصيل",
    "integration.inbound": "طلب مستلم",
    "integration.outbound": "نتيجة مرسلة",
    "integration.attempts": "المحاولات",
    "integration.retry": "إعادة المحاولة",
    "integration.retryQueued": "أُعيدت النتيجة إلى قائمة الإرسال.",
    "policies.geneCriteriaTitle": "معايير على مستوى الجين (PP2 وBP1 وBS2 وPM1)",
    "policies.geneCriteriaDefault": "لا توجد جينات منسّقة: وفق المواصفة العامة تبقى PP2 وBP1 وBS2 وPM1 للمراجع.",
    "policies.geneCriteriaFile": "قائمة الجينات للمعايير PP2 وBP1 وBS2 وPM1 (ملف)",
    "policies.approveGeneCriteria": "اعتماد المعايير على مستوى الجين",
    "workspace.interpretationSummary": "تفسير المتغير للتقرير (اختياري)",
    "workspace.interpretationPlaceholder": "ملخص الأدلة والاستنتاج كما يجب أن يظهر في التقرير. إذا تُرك فارغًا، يُطبع سبب الاعتماد.",
    "policies.labIdentity": "هوية المختبر وعبارات التقرير",
    "policies.labIdentityDefault": "غير مُعدّة: تُظهر التقارير اسم المؤسسة فقط مع عبارة المخاطر المتبقية القياسية.",
    "policies.labName": "اسم المختبر",
    "policies.labAddress": "العنوان",
    "policies.labContact": "التواصل (الهاتف، البريد الإلكتروني)",
    "policies.labDirector": "مدير المختبر",
    "policies.labAccreditations": "الاعتمادات (واحد في كل سطر، مثل رقم CAP أو ISO 15189)",
    "policies.labMethodology": "عبارة منهجية الفحص (بصياغة المختبر المعتمدة)",
    "policies.labNegative": "عبارة النتيجة السلبية والمخاطر المتبقية",
    "policies.approveLabIdentity": "اعتماد هوية التقرير",
    "reports.signoutReason": "بيان الاعتماد",
    "reports.signoutReasonPlaceholder": "أساس إصدار هذا التقرير",
    "variants.scopeCandidates": "مرشحة للتصنيف",
    "variants.title": "المتغيرات المحللة",
    "variants.scope": "النطاق",
    "variants.scopeCoding": "الترميزية ومواقع الربط",
    "variants.scopeAll": "الكل",
    "variants.gene": "الجين",
    "variants.maxAf": "أقصى تكرار في gnomAD",
    "variants.variant": "المتغير",
    "variants.consequence": "العاقبة",
    "variants.protein": "البروتين",
    "variants.gnomad": "تكرار gnomAD",
    "variants.clinvar": "ClinVar",
    "variants.classification": "التصنيف",
    "variants.review": "المراجعة",
    "variants.loading": "جارٍ تحميل المتغيرات…",
    "variants.noneMatch": "لا توجد متغيرات مطابقة للمرشحات.",
    "variants.previous": "السابق",
    "variants.next": "التالي",
    "quality.metricRecorded": "تم تسجيل مقياس الجودة.",
    "quality.assessed": "تم تسجيل تقييم الجودة",
    "quality.noAssay": "لا يوجد ملف جودة فحص مرتبط بهذا التحليل.",
    "quality.value": "القيمة",
    "quality.source": "المصدر",
    "quality.recordMetric": "تسجيل المقياس",
    "quality.reviewNote": "ملاحظة المراجع",
    "quality.assess": "التقييم وفق الملف",
    "assays.title": "ملفات ضبط الجودة للفحوص",
    "assays.name": "الفحص",
    "assays.version": "الإصدار",
    "assays.type": "النوع",
    "assays.rules": "معايير القبول",
    "assays.status": "الوضع",
    "assays.none": "لا توجد ملفات فحوص معرّفة.",
    "assays.new": "ملف فحص جديد",
    "assays.metric": "المقياس",
    "assays.direction": "القاعدة",
    "assays.threshold": "الحد",
    "assays.minimum": "الحد الأدنى",
    "assays.maximum": "الحد الأقصى",
    "assays.severity": "النتيجة عند عدم الاستيفاء",
    "assays.removeRule": "إزالة",
    "assays.addRule": "إضافة معيار",
    "assays.create": "إنشاء الملف",
    "assays.created": "تم إنشاء ملف الفحص.",
    "assays.dir.MIN": "لا يقل عن",
    "assays.dir.MAX": "لا يزيد عن",
    "assays.dir.RANGE": "ضمن نطاق",
    "assays.dir.EXACT": "يساوي",
    "nav.assays": "ملفات جودة الفحوص",
    "panels.none": "لا توجد لوحات في المكتبة.",
    "pedigree.colMember": "الفرد",
    "pedigree.colRelationship": "صلة القرابة",
    "pedigree.colSex": "الجنس",
    "pedigree.colStatus": "حالة الإصابة",
    "pedigree.colSampled": "مأخوذ منه عينة",
    "pedigree.proband": "الحالة الدالة",
    "pedigree.recordFamily": "تسجيل أفراد العائلة",
    "pedigree.recordHelp": "سجّل المريض الأساسي وكل قريب أدناه، واربط الأفراد الذين أُخذت منهم عينات بعيّناتهم.",
    "pedigree.specimen": "العيّنة",
    "pedigree.notSampled": "لم تؤخذ عيّنة",
    "pedigree.addMember": "إضافة فرد",
    "pedigree.parent": "الوالد",
    "pedigree.child": "الابن أو الابنة",
    "pedigree.addRelationship": "ربط الوالد بالابن",
    "pedigree.memberSaved": "سُجّل فرد العائلة.",
    "pedigree.relationshipSaved": "سُجّلت العلاقة بين الوالد والابن.",
    "settings.you": "أنت",
    "settings.ownRole": "لا يمكنك تغيير دورك بنفسك. اطلب ذلك من مسؤول أو مدير آخر.",
    "settings.confirmMemberChange": "هل تريد تغيير صلاحيات هذا الشخص الآن؟",
    "common.allowedRoles": "مسموح لـ",
    "cases.newCase": "حالة جديدة",
    "cases.continueIntake": "متابعة الاستقبال",
    "cases.allCases": "كل الحالات",
    "dashboard.colCase": "الحالة السريرية",
    "dashboard.colStatus": "الوضع",
    "dashboard.colAnalysis": "آخر تحليل",
    "dashboard.colSpecimens": "العينات",
    "dashboard.open": "فتح",
    "caseTabs.analysisVersion": "التحليل",
    "caseAccess.member": "العضو",
    "caseAccess.role": "الدور",
    "caseTabs.overview": "نظرة عامة",
    "caseTabs.clinical": "السريري",
    "caseTabs.family": "العائلة",
    "caseTabs.analysis": "التحليل",
    "caseTabs.quality": "الجودة",
    "caseTabs.triage": "الفرز",
    "caseTabs.variants": "المتغيرات",
    "caseTabs.review": "المراجعة",
    "caseTabs.reportability": "قابلية الإبلاغ",
    "caseTabs.report": "التقرير",
    "caseTabs.audit": "التدقيق",
    "caseTabs.allCases": "الحالات",
    "caseTabs.label": "الحالة",
    "caseTabs.urgent": "عاجل",
    "caseTabs.markUrgent": "وضع علامة عاجل",
    "caseTabs.priorityHelp": "تبدأ الحالات العاجلة المنتظرة قبل الحالات الاعتيادية.",
    "caseTabs.queuePlace": "الترتيب في قائمة الانتظار:",
    "caseTabs.archive": "أرشفة",
    "caseTabs.archived": "مؤرشف",
    "caseTabs.archivedHelp": "يحرر مساحة القرص. تُحفظ الملفات والمتغيرات المراجَعة والمرشحة والأدلة والتقارير وسجل التدقيق.",
    "caseTabs.archiveConfirm": "هل تريد أرشفة هذا التحليل؟ تُزال القائمة الكاملة للمتغيرات العادية ولا يمكن إنشاؤها مجددًا إلا بإعادة التحليل. يُحفظ التقرير والمتغيرات المراجَعة والمرشحة والأدلة والملفات.",
    "navGroups.work": "العمل",
    "navGroups.laboratory": "المختبر",
    "workspace.productName": "Variant",
    "cases.validationInProgress": "جارٍ التحقق…",
    "workspace.candidatesInScope": "مرشحة",
    "policies.eyebrow": "سياسة المختبر",
    "policies.title": "خطوط المعالجة المعتمدة ونطاق التفسير",
    "policies.loadFailed": "تعذر تحميل سياسات المختبر.",
    "policies.saved": "تم اعتماد نسخة السياسة.",
    "policies.saveFailed": "تعذر اعتماد السياسة.",
    "policies.versionRequired": "إصدار أداة الاستدعاء مطلوب (* لأي إصدار).",
    "policies.lastPipeline": "يجب أن يبقى خط معالجة معتمد واحد على الأقل.",
    "policies.removeReasonPrompt": "سبب إزالة خط المعالجة (10 أحرف على الأقل)",
    "policies.callerPipelines": "خطوط استدعاء المتغيرات المعتمدة",
    "policies.callerProfile": "أداة الاستدعاء",
    "policies.callerVersion": "الإصدار",
    "policies.acceptedDeviations": "اصطلاحات الحقول المقبولة",
    "policies.anyVersion": "أي إصدار",
    "policies.remove": "إزالة",
    "policies.noPipelines": "لا توجد خطوط معالجة معتمدة. تتطلب الملفات ذات الاصطلاحات الخاصة مراجعة المدير.",
    "policies.deviationField": "حقل FORMAT",
    "policies.deviationStatus": "الاصطلاح",
    "policies.sop": "مرجع الإجراء",
    "policies.reason": "السبب (10 أحرف على الأقل)",
    "policies.approvePipeline": "اعتماد خط المعالجة",
    "policies.candidateScope": "نطاق التصنيف",
    "policies.defaultScope": "الافتراضي: المتغيرات المرشحة سريرياً، تكرار سكاني ≤ 5%",
    "policies.scopeMode": "المتغيرات المصنفة",
    "policies.scopeClinical": "المرشحة سريرياً (مشفرة/تضفير، نادرة)",
    "policies.scopeAll": "جميع المتغيرات",
    "policies.maxAf": "الحد الأقصى للتكرار السكاني",
    "policies.approveScope": "اعتماد النطاق",
    "policies.history": "سجل النسخ",
    "audit.analysesCount": "تحليلات",
    "dashboard.apiError": "خطأ في الواجهة البرمجية",
    "triage.dataVersion": "البيانات",
    "audit.casesCount": "حالات",
    "audit.eventsCount": "أحداث",
    "audit.casesLoadFailed": "تعذر تحميل الحالات.",
    "audit.historyLoadFailed": "تعذر تحميل سجل التدقيق.",
    "reports.signedSha": "بصمة التقرير الموقّع",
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
    "cases.specimenRequired": "أدخل معرّف العينة واسم العينة المستخدم في الملف.",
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
    "review.s05b": "06 · الأدبيات / درجات التنبؤ / الوظيفة",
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
    "workspace.pageError": "تعذّر عرض هذه الصفحة",
    "workspace.pageErrorHelp": "لم يتأثر عملك المحفوظ. حاول مرة أخرى، وإذا تكرر ذلك فأبلغ مسؤول النظام بهذا النص:",
    "workspace.pageErrorRetry": "حاول مرة أخرى",
    "workspace.ownEvidence": "أضف دليلك",
    "workspace.ownEvidenceHelp": "ورقة علمية أو نتيجة عائلية أو نتيجة مختبرية. يمكن بعد ذلك ربطه بمعيار.",
    "workspace.ownEvidenceType": "نوع الدليل",
    "workspace.ownEvidenceSource": "المصدر (مثل رقم PMID)",
    "workspace.ownEvidenceStatement": "ما الذي يثبته",
    "workspace.ownEvidenceSave": "حفظ الدليل",
    "workspace.ownEvidenceSaved": "تم حفظ الدليل. يمكنك ربطه بمعيار.",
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
    "cases.sameFileTitle": "هذا الملف نفسه مستخدم بالفعل في حالة أخرى",
    "cases.sameFileExplain": "هذا متوقع عندما يُستخدم ملف VCF عائلي واحد لحالات الأقارب؛ وإلا فتحقق من أن هذا ملف المريض الصحيح. الحالات الأخرى:",
    "cases.callerReviewExplain": "اصطلاح حقول خاص بأداة الاستدعاء (مثل GP بمقياس Phred في DRAGEN). يتطلب قبول مدير المختبر وفق إجراء خط المعالجة.",
    "cases.callerReviewAccept": "القبول بصفة مدير المختبر",
    "cases.callerReviewSopPrompt": "مرجع إجراء التشغيل القياسي لمسار أداة الاستدعاء المعتمد:",
    "cases.callerReviewRecorded": "سُجلت مراجعة أداة الاستدعاء. يمكن الآن تحليل الملف.",
    "workspace.cancelAnalysis": "إلغاء التحليل",
    "workspace.downloadFhir": "تنزيل FHIR (السجل الصحي/نظام المختبر)",
    "workspace.resumeAnalysis": "استئناف التحليل",
    "workspace.resumeAnalysisHelp": "يعيد تشغيل التحليل من الخطوة التي توقف عندها مع الاحتفاظ بالخطوات المكتملة.",
    "workspace.analysisResumed": "أُدرج التحليل في قائمة الانتظار للاستئناف من الخطوة التي توقف عندها.",
    "workspace.cancelReasonPrompt": "سبب إلغاء هذا التحليل (يُسجَّل في سجل التدقيق):",
    "workspace.cancelRequested": "طُلب الإلغاء. سيتوقف التحليل عند أقرب نقطة آمنة.",
    "workspace.analysisCancelled": "أُلغي التحليل.",
    "workspace.analysisCancelFailed": "تعذّر إلغاء التحليل.",
    "workspace.checkpointPersisted": "التقدم محفوظ؛ تُستأنف العملية من هنا بعد إعادة التشغيل",
    "workspace.analyzedVariants": "المتغيرات التي تم تحليلها",
    "workspace.waitingAnalysis": "بانتظار اكتمال التحليل",
    "workspace.variantsWillPopulate": "تُملأ بعد التوصيف.",
    "workspace.completeReport": "تقرير المتغيرات الكامل",
    "workspace.allAnalyzedVariants": "جميع المتغيرات المحللة",
    "workspace.completeReportLead": "عرض الفحص المختبري؛ منفصل عن التقرير السريري.",
    "workspace.downloadCsv": "تنزيل CSV",
    "workspace.downloadJson": "تنزيل JSON",
    "workspace.noCompleteDataset": "لا توجد مجموعة بيانات كاملة للمتغيرات بعد",
    "workspace.completeDatasetPending": "متاح بعد التوصيف.",
    "workspace.first100Note": "أول 100 صف. نزّل CSV/JSON للبيانات الكاملة.",
    "workspace.variantEvidence": "أدلة المتغير",
    "workspace.noVariantSelected": "لم يتم اختيار متغير",
    "workspace.selectVariantAfterAnalysis": "اختر متغيرًا بعد اكتمال التحليل.",
    "workspace.canonical": "قياسي",
    "workspace.normalization": "التطبيع",
    "workspace.noEvidence": "لا توجد سجلات أدلة بعد",
    "workspace.humanDecisionWorkspace": "مساحة المراجعة السريرية",
    "workspace.reviewPending": "تتوفر المراجعة بعد اكتمال التفسير",
    "workspace.uploading": "جارٍ الرفع",
    "labImport.open": "استيراد من تخزين المختبر",
    "labImport.title": "تخزين المختبر",
    "labImport.help": "ملفات VCF التي كتبها خط التسلسل لديكم في مساحة المختبر المشتركة. يُقرأ الملف في مكانه ولا يُنقل أو يُعدَّل.",
    "labImport.notConfigured": "لم يُضبط تخزين المختبر لهذا التثبيت (LAB_IMPORT_ROOTS).",
    "labImport.importing": "جارٍ الاستيراد… تستغرق الملفات الكبيرة بضع دقائق.",
    "labImport.close": "إغلاق",
    "labImport.up": "للأعلى",
    "labImport.empty": "لا توجد مجلدات أو ملفات VCF هنا.",
    "labImport.import": "استيراد",
    "workspace.reviewNoAccess": "ليست لديك صلاحية مراجعة المتغيرات في هذه الحالة",
    "workspace.reviewNoAccessHint": "تتطلب مقترحات التصنيف واعتماده دور مراجع وصلاحية مراجعة ضمن فريق الحالة. تواصل مع مدير المختبر.",
    "workspace.automatedOutputProposed": "المخرجات الحسابية مقترحة حتى تتم مراجعتها.",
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
    "workspace.reportPending": "أنشئ المسودة في تبويب قابلية الإبلاغ عند انتهاء المراجعة.",
    "workspace.reportSignoutReason": "مبرر اعتماد التقرير",
    "workspace.reportSignoutReasonRequired": "أدخل مبرر اعتماد إصدار هذا التقرير.",
    "workspace.reportSignoutRoleHelp": "دورك في المختبر لا يملك صلاحية اعتماد التقرير.",
    "workspace.reportSignoutRoleChecking": "جارٍ التحقق من صلاحية اعتماد التقرير…",
    "workspace.finalizeReport": "اعتماد التقرير",
    "workspace.downloadPdf": "تنزيل PDF",
    "workspace.caseTimeline": "الخط الزمني للحالة",
    "workspace.auditReconstructable": "تُسجَّل إجراءات سير العمل في سجل الحالة.",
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
    "workspace.manualClassificationHelp": "لم يسجّل SIRALOOM تصنيفًا لهذا المتغير، فالقرار للمختص. راجع المعايير المقترحة أدناه، ثم سجّل التصنيف مع السبب والأدلة.",
    "workspace.manualClassificationResult": "التصنيف المقترح",
    "workspace.manualClassificationEvidence": "الدليل الداعم",
    "workspace.manualClassificationRationale": "مبرر التصنيف اليدوي",
    "workspace.manualClassificationSubmit": "حفظ المقترح اليدوي",
    "workspace.manualClassificationSaved": "تم حفظ المقترح اليدوي. تلزم المراجعة والاعتماد.",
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
    "workspace.analysisQueued": "تمت جدولة التحليل.",
    "workspace.analysisStartFailed": "فشل بدء التحليل.",
    "workspace.reviewStarted": "بدأت المراجعة.",
    "workspace.reviewReasonRequired": "يلزم إدخال سبب للمراجعة.",
    "workspace.reasonRequired": "يلزم إدخال سبب.",
    "workspace.moreEvidenceRequested": "تم طلب مزيد من الأدلة؛ يظل التصنيف معلقًا.",
    "workspace.approvalReasonRequired": "يلزم إدخال سبب للموافقة.",
    "workspace.classificationApproved": "تم اعتماد التصنيف.",
    "workspace.reportFinalized": "تم اعتماد التقرير نهائيًا.",
    "workspace.reportFinalizationFailed": "فشل اعتماد التقرير نهائيًا.",
    "workspace.reportRefreshFailed": "تم تسجيل الاعتماد؛ تعذر تحديث الحالة.",
    "workspace.exportQueued": "تمت جدولة تصدير سجل الحالة.",
    "workspace.exportFailed": "فشل تصدير الحالة.",
    "workspace.backendReconnectingPrefix": "جارٍ إعادة اتصال الخادم الخلفي: ",
    "workspace.connectionUnavailable": "الاتصال غير متاح",
    "workspace.inputRegisteredPrefix": "تم استلام الملف وحفظه.",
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
    "workspace.specimenSection": "العينات",
    "workspace.blood": "دم",
    "workspace.saliva": "لعاب",
    "workspace.buccal": "مسحة شدقية",
    "workspace.other": "أخرى",
    "workspace.inputSection": "الإدخال",
    "workspace.phaseOne": "المرحلة 1",
    "workspace.choose": "اختيار",
    "workspace.artifactId": "معرّف الأثر",
    "workspace.executionSection": "التحاليل",
    "workspace.interpretationSection": "التفسير",
    "workspace.position": "الموضع",
    "workspace.refAlt": "المرجع / البديل",
    "workspace.build": "إصدار الجينوم",
    "workspace.review": "المراجعة",
    "workspace.selected": "محدد",
    "workspace.open": "فتح",
    "workspace.evidenceSection": "الأدلة",
    "workspace.reviewSection": "المراجعة",
    "workspace.decisionHistory": "سجل القرارات",
    "workspace.reportSection": "التقرير",
    "workspace.auditSection": "التدقيق وسلسلة المصدر",
    "workspace.auditLead": "أحداث سير العمل والموارد والأدلة والمراجعة والتقارير.",
    "workspace.footer": "النتائج خاضعة لمراجعة المختبر والتحقق منه.",
    "workspace.reanalysisTitle": "إعادة التحليل",
    "workspace.reanalysisLead": "تنشئ نسخة تحليل جديدة؛ يبقى التحليل المكتمل دون تغيير.",
    "workspace.reanalysisRequest": "طلب إعادة التحليل",
    "workspace.reanalysisNotification": "قد يؤثر تحديث مورد علمي في حالة مكتملة.",
    "workspace.reanalysisAffected": "أول مرحلة متأثرة",
    "workspace.markRead": "تحديد كمقروء",
    "reports.validationDisclaimer": "التحقق من البرنامج لا يغني عن تحقق المختبر أو الاعتماد أو الترخيص التنظيمي.",
    "nav.resources": "البيانات المرجعية",
    "resources.eyebrow": "تهيئة المختبر",
    "resources.title": "البيانات المرجعية",
    "resources.lead": "البيانات المنشورة التي يعتمد عليها كل تحليل: الإصدار المستخدم وكيفية تثبيت إصدار جديد.",
    "resources.refresh": "تحديث",
    "resources.catalog": "سجل الموارد",
    "resources.register": "تسجيل مورد",
    "resources.registerHelp": "تدخل الموارد الجديدة كمرشحة.",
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
    "resources.qualificationBlocked": "فشل التأهيل. عالج العوائق المذكورة.",
    "resources.qualificationRunning": "الفحص جارٍ. تبحث هذه الصفحة عن النتيجة كل 15 ثانية.",
    "resources.approvalRequested": "تم إنشاء طلب الموافقة.",
    "resources.approvalDecided": "تم تسجيل قرار الموافقة.",
    "resources.activated": "تم طلب تفعيل المورد.",
    "resources.apiUnavailable": "تعذر الوصول إلى واجهة الموارد.",
    "resources.lifecycleNote": "تسجيل ← تجهيز ← تأهيل ← اعتماد ← تفعيل",
    "resources.stagingGap": "يتطلب التنزيل ثلاثة أشياء من الناشر: عنوانًا مسموحًا به وبصمة الملف (SHA-256) وحجم الملف.",
    "resources.profiles": "ملفات التحليل المضمنة",
    "resources.profileHelp": "تحدد الملفات القدرات المطلوبة لكل تحليل.",
    "resources.requiredCapabilities": "القدرات المطلوبة",
    "resources.accessPolicy": "سياسة موارد المختبر",
    "resources.candidateOnly": "مرشّح فقط",
    "resources.organization": "المؤسسة",
    "resources.sourceExecutionMetadata": "بيانات المصدر والتنفيذ",
    "resources.sourceExecutionHelp": "عقود المصدر والتنفيذ بصيغة JSON. بدون أسرار.",
    "resources.loadError": "تعذر تحميل بيانات الموارد.",
    "resources.operationFailed": "فشلت عملية المورد.",
    "resources.providerFailures": "إخفاقات اكتشاف المزوّد العلمي",
    "resources.providerFailureRecords": "سجل إخفاقات المزوّد",
    "resources.providerFailuresHelp": "أحدث إخفاقات الاكتشاف من سجل التدقيق.",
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
    "workspace.pipelineName": "مسار SIRALOOM لمتغيرات الخط الإنتاشي (SNV وIndel)",
    "workspace.pipelineValidated": "تُستخدم خطوات التحليل نفسها لكل حالة. ويتحقق مختبركم من صلاحيتها بعيناته.",
    "workspace.technicalDetails": "التفاصيل التقنية",
    "workspace.assayProfile": "ملف ضبط جودة الفحص المخبري",
    "workspace.noClinicalAssay": "لم يتم اختيار فحص · للتقييم التحليلي فقط",
    "workspace.assayQcGateNotice": "يتطلب اعتماد التقرير ملف فحص نشطاً وتقييم جودة ناجحاً.",
    "workspace.preflightTitle": "فحص البيانات المرجعية",
    "workspace.preflightBlocked": "لم يبدأ: هناك شيء ناقص",
    "workspace.preflightReady": "خطة الموارد جاهزة",
    "workspace.preflightDetails": "افحص جاهزية المراحل والموارد المحددة",
    "workspace.preflightIssues": "مشكلات الموارد",
    "workspace.preflightNoIssues": "جميع البيانات المرجعية المطلوبة جاهزة.",
    "cnv.kind": "ما الذي يُحلَّل",
    "cnv.kindSmall": "متغيرات صغيرة (SNV وindel)",
    "cnv.kindCnv": "تغيرات عدد النسخ",
    "cnv.kindHelp": "يجب أن يحوي الملف استدعاءات عدد النسخ من برنامجكم. المصادر: قائمة الجينات، والحساسية للجرعة من ClinGen، وgnomAD-SV.",
    "cnv.facts": "تغير عدد النسخ",
    "cnv.change": "التغير",
    "cnv.loss": "فقد",
    "cnv.gain": "زيادة",
    "cnv.copies": "عدد النسخ:",
    "cnv.place": "الموضع",
    "cnv.uncertain": "عدم اليقين في البداية / النهاية",
    "cnv.population": "السكان",
    "cnv.populationMissing": "‏gnomAD-SV غير مثبت",
    "cnv.populationNone": "لا يوجد تغير سكاني يغطي هذا التغير",
    "cnv.regions": "مناطق قيّمها ClinGen",
    "cnv.region": "المنطقة",
    "cnv.covered": "المغطى",
    "cnv.hi": "درجة الفقد",
    "cnv.ts": "درجة الزيادة",
    "cnv.genes": "الجينات المشفرة للبروتين",
    "cnv.part": "الجزء المتأثر",
    "cnv.whole": "الجين كاملًا",
    "cnv.exon": "إكسون",
    "cnv.intron": "إنترون فقط",
    "cnv.all": "عرض جميع الجينات",
    "cnv.fewer": "عرض أقل",
    "cnv.scoreHelp": "درجات ClinGen: ‏3 أدلة كافية، 2 بعض الأدلة، 1 أدلة قليلة، 0 لا أدلة، 30 مرض متنحٍ، 40 الحساسية للجرعة غير مرجحة.",
    "cnv.points": "النقاط (ACMG/ClinGen 2020)",
    "cnv.total": "المجموع",
    "cnv.limits": "‏0.99 أو أكثر: ممرض. من 0.90 إلى 0.98: مرجح الإمراض. من ‎-0.90 إلى ‎-0.98: مرجح الحميدية. ‎-0.99 أو أقل: حميد. وما بينها: غير محدد الأهمية.",
    "cnv.criterion": "المعيار",
    "cnv.meaning": "المعنى",
    "cnv.value": "النقاط",
    "cnv.basis": "الأساس",
    "cnv.basisHelp": "منشورات أو حالات أو نتائج عائلية",
    "cnv.proposed": "مقترح",
    "cnv.check": "يرجى التحقق",
    "cnv.counts": "يُحتسب",
    "cnv.remove": "إزالة",
    "cnv.removed": "أزالها المراجع:",
    "cnv.add": "إضافة معيار",
    "cnv.why": "لماذا تُغيَّر النقاط؟",
    "cnv.save": "حفظ النقاط",
    "cnv.manual": "يقترح SIRALOOM النقاط من محتوى الجينات وClinGen وبيانات السكان فقط. أدخل بنفسك الحالات المنشورة (القسم 4) وأدوات التنبؤ (2H) والعائلة (القسم 5).",
    "cnv.calls": "استدعاءات عدد النسخ",
    "cnv.toDecide": "بحاجة إلى قرار",
    "cnv.decision": "القرار",
    "cnv.decision.CANDIDATE": "بحاجة إلى قرار",
    "cnv.decision.COMMON": "شائع في السكان",
    "cnv.decision.NO_EXON": "لا إكسون ولا منطقة معروفة",
    "cnv.decision.OUTSIDE_PANEL": "خارج لوحة الجينات",
    "cnv.leftOut": "سجلات لم تُقرأ كاستدعاء",
    "pgx.title": "الجينات والأدوية",
    "pgx.add": "إضافة نتيجة للجينات والأدوية (علم الأدوية الجيني، HLA)",
    "pgx.addHelp": "الملفات: DRAGEN targeted.json أو .hla.tsv، أو جدول الاستدعاءات من PharmCAT (.report.tsv)، أو جدول بالجين والنمط الجيني. أو أدخل الأنماط الجينية.",
    "pgx.allGenes": "الكل",
    "pgx.formHelp": "الكروموسومان بشرطة مائلة، مثل *1/*2. ويمكن كتابة HLA أيضًا هكذا: \"*57:01 negative\".",
    "pgx.change": "أدوية لها نصيحة خاصة",
    "pgx.noChange": "لا دواء له نصيحة خاصة بحسب الجينات المفحوصة.",
    "pgx.medicine": "الدواء",
    "pgx.advice": "نصيحة CPIC",
    "pgx.strength": "القوة",
    "pgx.strength.Optional": "اختيارية",
    "pgx.strength.Moderate": "متوسطة",
    "pgx.strength.Strong": "قوية",
    "pgx.notExamined": "لم يُفحص",
    "pgx.usual": "أدوية لها النصيحة المعتادة",
    "pgx.uncertain": "لا نصيحة، لأن أحد الجينات بلا نتيجة مؤكدة",
    "pgx.noAdvice": "لا يقدم CPIC نصيحة لهذه النتيجة",
    "pgx.quoted": "النصيحة منقولة حرفيًا من CPIC بالإنجليزية. وقد توجد نصائح أحدث في www.clinpgx.org. يقرر شخص ويوقّع التقرير.",
    "genes.category.USUAL": "معتاد",
    "genes.category.CHANGES_MEDICINES": "يؤثر في الأدوية",
    "policies.pgx": "تفسير الجينات والأدوية",
    "policies.pgxHelp": "جينات تغير تأثير الأدوية، وأليلات HLA المرتبطة بتفاعلات شديدة. غير مفعّل حتى يقارن مختبركم برنامجه أو طريقته بعينات معروفة النتائج.",
    "chromosomes.title": "عدد الكروموسومات",
    "chromosomes.chromosome": "الكروموسوم",
    "chromosomes.classHelp": "يأتي الاقتراح من منشورات عن هذا الكروموسوم، والقرار لك.",
    "chromosomes.add": "إضافة نتيجة عن عدد الكروموسومات",
    "chromosomes.addHelp": "كروموسومات كاملة مفقودة أو زائدة، أيضًا في جزء من الخلايا. الملفات: DRAGEN ploidy.vcf.gz أو ploidy_estimation_metrics.csv، وGATK contig_ploidy.tsv. أو أدخل النتيجة، مثل نتيجة النمط النووي أو FISH أو QF-PCR.",
    "chromosomes.sexOrdered": "طُلب فحص X وY أيضًا. من دون هذه العلامة لا تُقرأ نتيجتهما.",
    "chromosomes.methodExample": "نمط نووي، 30 خلية",
    "chromosomes.examined": "الكروموسومات المفحوصة (دون X وY)",
    "chromosomes.all": "من 1 إلى 22",
    "chromosomes.none": "لا شيء، فقط X وY",
    "chromosomes.changes": "الكروموسومات المتغيرة",
    "chromosomes.noChanges": "لم يُدخل شيء: لكل الكروموسومات المفحوصة نسختان.",
    "chromosomes.copies": "النسخ",
    "chromosomes.percent": "نسبة الخلايا، %",
    "chromosomes.addChange": "إضافة كروموسوم",
    "chromosomes.sexLines": "السلالات الخلوية لـ X وY (المجموع 100%)",
    "chromosomes.karyotype": "النمط النووي",
    "chromosomes.addLine": "إضافة سلالة خلوية ثانية",
    "genes.category.CHANGED": "عدد غير طبيعي",
    "genes.category.NOT_READ": "لم يُقرأ",
    "policies.chromosomes": "تفسير عدد الكروموسومات",
    "policies.chromosomesHelp": "الكروموسومات الكاملة المفقودة والزائدة، أيضًا في جزء من الخلايا. غير مفعّل حتى يقارن مختبركم برنامجه أو طريقته بعينات معروفة النتائج.",
    "genes.ordered": "ما الجينات المطلوبة؟ لا يُقرأ شيء من غيرها",
    "genes.name.SMN1": "SMN1 (الضمور العضلي الشوكي)",
    "genes.name.HBA": "ألفا غلوبين (ثلاسيميا ألفا)",
    "genes.name.CYP21A2": "CYP21A2 (فرط تنسج الكظر الخلقي)",
    "genes.name.GBA1": "GBA1 (غوشيه؛ احتمال باركنسون)",
    "genes.name.PMS2": "PMS2 (متلازمة لينش؛ احتمال السرطان)",
    "genes.side1": "التغيرات، الكروموسوم الأول",
    "genes.side2": "التغيرات، الكروموسوم الثاني",
    "genes.sideHelp": "مثل c.955C>T أو deletion. افصل بين عدة تغيرات بفاصلة. فارغ: لم يُعثر على شيء.",
    "genes.phased": "ثبت أنها على كروموسومين مختلفين (مثلًا بفحص الوالدين)",
    "genes.total.CYP21A2": "نسخ CYP21A2 وCYP21A1P معًا",
    "genes.total.GBA1": "نسخ GBA1 وGBAP1 معًا",
    "genes.total.PMS2": "نسخ PMS2 (الإكسونات 11 إلى 15)",
    "rearrangements.kind": "الانقلابات والانتقالات والإدراجات والعناصر المتنقلة",
    "rearrangements.kindHelp": "يحتاج إلى ملف VCF من برنامج للمتغيرات البنيوية، مثل Manta أو DRAGEN أو DELLY، أو من برنامج للعناصر المتنقلة مثل MELT أو xTea. أما الفقد والزيادة فيتبعان تحليل عدد النسخ.",
    "rearrangements.noElements": "لا يذكر الملف عناصر متنقلة (Alu وLINE-1 وSVA). ربما لا يبحث عنها برنامجكم؛ أما MELT وxTea فيبحثان عنها.",
    "rearrangements.change": "التغير",
    "rearrangements.others": "أخرى جرى فحصها",
    "rearrangements.notShown": "لا حاجة إلى قرار بشأن هذه",
    "rearrangements.noPopulation": "gnomAD-SV غير مثبّت، لذلك تبقى التغيرات الشائعة والأخطاء المتكررة في القائمة.",
    "rearrangements.classHelp": "لا يوجد نظام نقاط لهذه التغيرات. يعتمد الاقتراح على الجين المقطوع، والقرار لك.",
    "policies.rearrangements": "تفسير إعادة الترتيب",
    "policies.rearrangementsHelp": "الانقلابات والانتقالات والإدراجات. غير مفعّل حتى يقارن مختبركم برنامجه بعينات معروفة النتائج.",
    "repeats.kind": "تمدد التكرارات",
    "repeats.kindHelp": "يحتاج إلى ملف VCF من برنامج للتكرارات: ExpansionHunter أو DRAGEN أو TRGT. ومع لوحة جينات تُفحص جيناتها فقط.",
    "repeats.count": "عدد التكرارات",
    "repeats.ranges": "الحدود",
    "repeats.normalTo": "طبيعي حتى",
    "repeats.diseaseFrom": "مرضي من",
    "repeats.missing": "غير موجود في الملف، لم يُفحص",
    "repeats.category.NORMAL": "طبيعي",
    "repeats.category.INTERMEDIATE": "بين الطبيعي والمرضي",
    "repeats.category.REDUCED": "نطاق مرضي غير مؤكد",
    "repeats.category.PREMUTATION": "طفرة أولية",
    "repeats.category.EXPANDED": "نطاق مرضي",
    "repeats.category.CARRIER": "حامل",
    "repeats.category.SIZE_UNCERTAIN": "الطول غير مؤكد",
    "repeats.category.MOTIF_UNKNOWN": "النمط غير معروف",
    "repeats.category.NO_RESULT": "لا نتيجة موثوقة",
    "policies.repeats": "تفسير تمدد التكرارات",
    "policies.repeatsHelp": "غير مفعّل حتى يقارن مختبركم برنامج التكرارات بعينات معروفة طول التكرار.",
    "genes.title": "الجينات المتكررة",
    "genes.method": "الطريقة",
    "genes.result": "النتيجة",
    "genes.meaning": "المعنى",
    "genes.category.NORMAL": "طبيعي",
    "genes.category.NOT_CARRIER": "ليس حاملًا بحسب النسخ",
    "genes.category.CARRIER": "حامل",
    "genes.category.AFFECTED": "مرض",
    "genes.category.PREDISPOSITION": "استعداد للسرطان",
    "genes.category.RISK_RAISED": "احتمال أعلى لأن يكون حاملًا",
    "genes.category.NO_RESULT": "لا نتيجة",
    "genes.category.UNSETTLED": "يحتاج إلى توضيح",
    "genes.category.EXTRA_COPY": "نسخة جين إضافية",
    "genes.class": "التصنيف",
    "genes.why": "لماذا يُغيَّر التصنيف؟",
    "genes.save": "حفظ التصنيف",
    "genes.classHelp": "هذه تغيرات معروفة، لذلك لا تُحسب معايير. التصنيف المقترح مأخوذ من المصدر أدناه، والقرار لك.",
    "genes.add": "إضافة نتيجة لـ SMN1 أو ألفا غلوبين أو CYP21A2 أو GBA1 أو PMS2",
    "genes.addHelp": "تحتاج هذه الجينات إلى برنامج خاص أو طريقة مخبرية. الملفات: DRAGEN targeted.json وSMNCopyNumberCaller وGauchian وParaphase. أو أدخل النتيجة يدويًا، مثل نتيجة MLPA.",
    "genes.way": "كيف؟",
    "genes.wayFile": "ملف من برنامج",
    "genes.wayForm": "إدخال يدوي",
    "genes.file": "الملف",
    "genes.unknown": "لا نتيجة",
    "genes.smn1": "نسخ SMN1 (الإكسون 7)",
    "genes.smn2": "نسخ SMN2 (الإكسون 7)",
    "genes.marker": "علامة الحامل الصامت (c.*3+80T>G وc.*211_*212del)",
    "genes.notExamined": "لم تُفحص",
    "genes.notFound": "لم يُعثر عليها",
    "genes.found": "عُثر عليها",
    "genes.modifier": "نسخ SMN2 التي تحمل c.859G>C",
    "genes.first": "ألفا غلوبين، الكروموسوم الأول",
    "genes.second": "ألفا غلوبين، الكروموسوم الثاني",
    "genes.examined": "فُحصت المتغيرات غير الحذفية",
    "genes.variant": "متغير في HBA1 أو HBA2",
    "genes.onCopies": "على كم نسخة",
    "genes.addVariant": "إضافة متغير",
    "genes.confirmSample": "تحققت من أن هذا الملف يخص هذا المريض",
    "genes.start": "إضافة وتفسير",
    "policies.genes": "تفسير الجينات المتكررة",
    "policies.genesHelp": "SMN1 وألفا غلوبين وCYP21A2 وGBA1 وPMS2. غير مفعّل حتى يقارن مختبركم برنامجه أو طريقته بعينات معروفة النتائج.",
    "mito.kind": "DNA الميتوكوندريا",
    "mito.kindHelp": "يقرأ استدعاءات chrM في الملف مع نسبتها. المصادر: متغيرات الميتوكوندريا في gnomAD وClinVar.",
    "mito.facts": "متغير ميتوكوندري",
    "mito.level": "نسبة تغاير البلازما",
    "mito.depth": "العمق",
    "mito.effect": "الأثر",
    "mito.population": "gnomAD",
    "mito.populationText": "{a} من {n} شخصًا في جميع النسخ تقريبًا، و{b} في جزء من النسخ",
    "mito.levelHelp": "قد تختلف النسبة بين الأنسجة. وقد تكون في الدم أقل منها في العضلات أو البول وتنخفض مع العمر.",
    "mito.criteria": "معايير DNA الميتوكوندريا (ACMG/AMP 2020)",
    "mito.class": "التصنيف من المعايير",
    "mito.conflict": "توجد معايير مؤيدة وأخرى معارضة. يبقى التصنيف غير محدد حتى تحسم الأمر.",
    "mito.strength": "القوة",
    "mito.none": "لا يوجد معيار بعد",
    "mito.why": "لماذا تُغيَّر المعايير؟",
    "mito.save": "حفظ المعايير",
    "mito.manual": "يقترح SIRALOOM فقط التكرار وكودونات التوقف الجديدة وانزياحات الإطار وتغيرات الطول والتغيرات الصامتة. أدخل بنفسك المرضى والعائلة والدراسات الوظيفية وأدوات التنبؤ.",
    "mito.calls": "استدعاءات الميتوكوندريا",
    "mito.limit": "أدنى نسبة قُيّمت، باستثناء المتغيرات الممرضة المعروفة في ClinVar:",
    "mito.decision.CANDIDATE": "يحتاج إلى قرار",
    "mito.decision.COMMON": "شائع في السكان",
    "mito.decision.NO_GENE": "خارج الجينات",
    "mito.decision.SYNONYMOUS": "البروتين لا يتغير",
    "mito.decision.LOW_LEVEL": "أقل من أدنى نسبة",
    "mito.decision.FILTERED_BY_THE_CALLER": "وسمه برنامج الاستدعاء بأنه مشكوك فيه",
    "policies.mito": "تفسير متغيرات الميتوكوندريا",
    "policies.mitoHelp": "غير مفعّل حتى يتحقق منه مختبركم باستخدام برنامج الاستدعاء لديه وعينات معروفة النتائج، لكل نسيج تفحصونه.",
    "policies.mitoLevel": "أدنى نسبة تم التحقق منها",
    "dataSources.use.gnomad_mt": "مدى تكرار متغيرات الميتوكوندريا. مطلوب لتحليل DNA الميتوكوندريا.",
    "combined.title": "متغير صغير وتغير في عدد النسخ في الجين نفسه",
    "combined.small": "المتغير الصغير",
    "combined.aside": "نُظر فيه ولن يُدرج",
    "combined.all": "عرض الكل",
    "combined.help": "قورن بأحدث تحليل مكتمل من النوع الآخر. لا يغيّر هذا أي تصنيف. لا تظهر التغيرات المصنفة حميدة.",
    "combined.phaseHelp": "لمعرفة هل هما على نسختين مختلفتين، أدخل الأنماط الجينية للوالدين لكلا المتغيرين (الخطوة 1، العائلة). لتغير عدد النسخ أدخل 0/1 أو 0/0 بنفسك.",
    "combined.pm3": "تحمل النسخة الأخرى تغيرًا مصنفًا مسببًا للمرض. إذا كان المرض متنحيًا، فانظر في المعيار PM3 للمتغير الصغير.",
    "combined.half": "سيُظهر هذا التقرير طرفًا واحدًا فقط من هذه الأزواج. أدرج التحليل الآخر، أو تأكد من أن استبعاد الطرف الآخر صحيح.",
    "combined.inside": "{h} من {n} من المتغيرات الصغيرة المقروءة جيدًا داخل هذا الفقد متغايرة الزيجوت.",
    "combined.insideNone": "لا يوجد داخل هذا الفقد متغير صغير مقروء جيدًا، فلا يمكن للمتغيرات الصغيرة أن تؤكده.",
    "combined.insideAgainst": "مع بقاء نسخة واحدة يجب ألا يوجد أي منها: هذا يعارض وجود الفقد، أو يشير إلى تغير فسيفسائي. افحص القراءات.",
    "reports.joined": "تضمين في التقرير نفسه",
    "reports.joinedHelp": "يجب أن يكون كل تحليل قد رُوجع وأصبح جاهزًا بذاته.",
    "policies.cnv": "تفسير تغيرات عدد النسخ",
    "policies.cnvHelp": "غير مفعّل حتى يتحقق منه مختبركم باستخدام برنامج الاستدعاء لديه وعينات معروفة النتائج. لا توجد بعد دراسة توافق من SIRALOOM.",
    "policies.cnvState": "الحالة",
    "policies.cnvOff": "غير مفعّل",
    "policies.cnvOn": "مفعّل",
    "policies.cnvValidation": "أين وُثّق التحقق لديكم؟",
    "policies.approveCnv": "اعتماد",
    "dataSources.use.mane": "الجينات المشفرة للبروتين مع نسخة متفق عليها لكل جين. مطلوبة لتغيرات عدد النسخ.",
    "dataSources.use.clingen_dosage": "الجينات والمناطق المعروف أن نقص نسخة منها أو زيادتها يسبب المرض. مطلوبة لتغيرات عدد النسخ.",
    "dataSources.use.gnomad_sv": "مدى تكرار الفقد والزيادة في السكان. بدونه تبقى التغيرات الشائعة في القائمة.",
    "workspace.profileWes38": "تسلسل الإكسوم القياسي · GRCh38",
    "workspace.profileWgs38": "تسلسل الجينوم القياسي · GRCh38",
    "workspace.profileWes37": "تسلسل الإكسوم القياسي · GRCh37",
    "workspace.files": "ملفات الحالة",
    "workspace.filesLead": "الملفات التي قدمتها والملفات التي أنشأها SIRALOOM.",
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
    "resources.globalDiscoveryNotice": "إصدار مكتشف مركزياً؛ سجّل نسخة خاصة بالمختبر لاستخدامه.",
    "resources.prepareStaging": "التحضير وفحص التخزين",
    "resources.executeStaging": "التنزيل والتحقق",
    "resources.stagingRecords": "محاولات التجهيز",
    "resources.sourceUrl": "رابط المصدر أو مسار ملف مثبت في المختبر",
    "resources.expectedSize": "الحجم المتوقع (بايت)",
    "resources.expectedSha256": "بصمة SHA-256 المتوقعة",
    "resources.storageAvailable": "مساحة التخزين المتاحة",
    "resources.storageRequired": "مساحة التخزين المطلوبة",
    "resources.allowedHosts": "نطاقات الناشرين المعتمدة",
    "resources.localSourceRoots": "مجلدات المصدر المثبتة في المختبر",
    "resources.localStagingDisabled": "التجهيز المحلي معطل: لم تُضبط مجلدات مصدر مثبتة في المختبر.",
    "resources.remoteStagingDisabled": "التجهيز عن بُعد معطل: لا يوجد ناشرون معتمدون.",
    "resources.noStagingRecords": "لا توجد محاولات تجهيز لهذا الإصدار.",
    "resources.stagingQueued": "تمت جدولة التجهيز.",
    "resources.stagingRunning": "التجهيز قيد التنفيذ",
    "resources.stagingCompleted": "اكتمل التجهيز والتحقق من السلامة",
    "resources.stagingBlocked": "التجهيز محظور. راجع خطأ الجاهزية أو سلامة البيانات.",
    "resources.stagingError": "خطأ التجهيز",
    "resources.resourceCacheRoot": "مخزن الموارد المؤقت",
    "resources.retryStaging": "إعادة محاولة التجهيز",
    "resources.stagingPolicy": "التجهيز عن بُعد: إصدارات HTTPS العامة المعتمدة فقط.",
    "resources.observedSize": "الحجم الفعلي",
    "resources.observedSha256": "بصمة SHA-256 الفعلية",
    "workspace.capacityPreflight": "فحص المساحة الحرة على القرص",
    "workspace.capacityEstimate": "السعة المقدرة المطلوبة",
    "workspace.capacityNotConfigured": "فحص المساحة الحرة على القرص متوقف.",
    "workspace.capacityReservationNotProvided": "تقدير فقط؛ المساحة غير محجوزة.",
    "workspace.availableStorage": "المتاح",
    "workspace.totalStorage": "الإجمالي",
    "workspace.storageCapacityIssue": "مشكلة في السعة",
    "resources.storageCapacity": "سعة تخزين النشر",
    "resources.uploadLimit": "حد الرفع المضبوط",
    "resources.capacityPreflightEnabled": "تُفحص مساحة القرص قبل كل تحليل",
    "resources.capacityPreflightDisabled": "لا تُفحص مساحة القرص قبل التحليل",
    "resources.totalStorage": "الإجمالي",
    "resources.usedStorage": "المستخدم",
    "resources.freeStorage": "المتاح",
    "resources.storageWritable": "قابل للكتابة",
  },
};
