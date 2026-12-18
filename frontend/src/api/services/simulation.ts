import { requestJson, type RequestOptions } from '../client.ts'
import type { ApiRequest, ApiResponse } from '../generated/api.generated.ts'
import type { PresetTemplateId } from '../../types/scientific-model.ts'

export const simulationApi = {
  getPresets: (options?: RequestOptions) =>
    requestJson('GET /api/scene-lab/virtual/presets', options),

  getCapabilities: (options?: RequestOptions) =>
    requestJson('GET /api/scene-lab/virtual/capabilities', options),

  getPresetSpec: (templateId: PresetTemplateId, options?: RequestOptions) =>
    requestJson('GET /api/scene-lab/virtual/preset-spec/{template_id}', {
      ...options,
      params: { template_id: templateId },
    }),

  checkCompatibility: (
    body: ApiRequest<'POST /api/scene-lab/virtual/spec/check-compatibility'>,
    options?: RequestOptions,
  ) =>
    requestJson('POST /api/scene-lab/virtual/spec/check-compatibility', { ...options, body }),

  synthesizeSpec: (
    body: ApiRequest<'POST /api/scene-lab/virtual/spec/synthesize'>,
    options?: RequestOptions,
  ) =>
    requestJson('POST /api/scene-lab/virtual/spec/synthesize', { ...options, body }),

  observeSpec: (
    body: ApiRequest<'POST /api/scene-lab/virtual/spec/observe'>,
    options?: RequestOptions,
  ) =>
    requestJson('POST /api/scene-lab/virtual/spec/observe', { ...options, body }),

  adaptInstrumentWindow: (
    body: ApiRequest<'POST /api/scene-lab/virtual/adapt-instrument-window'>,
    options?: RequestOptions,
  ) =>
    requestJson('POST /api/scene-lab/virtual/adapt-instrument-window', { ...options, body }),

  deriveOpticsForSource: (
    body: ApiRequest<'POST /api/scene-lab/virtual/derive-optics-for-source'>,
    options?: RequestOptions,
  ) =>
    requestJson('POST /api/scene-lab/virtual/derive-optics-for-source', { ...options, body }),

  saveInstrumentConfig: (
    body: ApiRequest<'POST /api/scene-lab/virtual/configs'>,
    options?: RequestOptions,
  ) =>
    requestJson('POST /api/scene-lab/virtual/configs', { ...options, body }),

  loadInstrumentConfig: (configId: string, options?: RequestOptions) =>
    requestJson('GET /api/scene-lab/virtual/configs/{config_id}', {
      ...options,
      params: { config_id: configId },
    }),

  convertArIIAbundance: (
    body: ApiRequest<'POST /api/scene-lab/virtual/convert-ar-ii-abundance'>,
    options?: RequestOptions,
  ) =>
    requestJson('POST /api/scene-lab/virtual/convert-ar-ii-abundance', { ...options, body }),

  runSweep: (
    body: ApiRequest<'POST /api/scene-lab/virtual/sweep'>,
    options?: RequestOptions,
  ): Promise<ApiResponse<'POST /api/scene-lab/virtual/sweep'>> =>
    requestJson('POST /api/scene-lab/virtual/sweep', { ...options, body }),

  getSweepAxes: (
    body: ApiRequest<'POST /api/scene-lab/virtual/spec/sweep-axes'>,
    options?: RequestOptions,
  ) =>
    requestJson('POST /api/scene-lab/virtual/spec/sweep-axes', { ...options, body }),

  replayRun: (runId: string, options?: RequestOptions) =>
    requestJson('POST /api/scene-lab/virtual/runs/{run_id}/replay', {
      ...options,
      params: { run_id: runId },
    }),

  getArchivedConfiguration: (runId: string, options?: RequestOptions) =>
    requestJson('GET /api/scene-lab/virtual/runs/{run_id}/configuration', {
      ...options,
      params: { run_id: runId },
    }),

  replaySweep: (runId: string, options?: RequestOptions) =>
    requestJson('POST /api/scene-lab/virtual/sweeps/{run_id}/replay', {
      ...options,
      params: { run_id: runId },
    }),
}
