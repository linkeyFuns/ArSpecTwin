import type { ApiSchemas } from './api.generated'

export type ScientificModelSpec = ApiSchemas['ScientificModelSpec']
export type ScientificPreset = ApiSchemas['ScientificPresetDescriptor']
export type ModelCapability = ApiSchemas['ModelCapabilityRecord']
export type SourceRequest = ApiSchemas['VirtualPhysicsRequest']
export type SourceResult = ApiSchemas['VirtualSynthesizeResponse']
export type TransientDrive = ApiSchemas['VirtualTransientDrive']
export type TransientSource = ApiSchemas['VirtualTransientSourcePreview']
export type ArIIAbundance = ApiSchemas['ArIIAbundance']
export type TabulatedEEDF = ApiSchemas['M2EEDFCRRequest']
export type SourceMode = NonNullable<SourceRequest['species_mode']>
