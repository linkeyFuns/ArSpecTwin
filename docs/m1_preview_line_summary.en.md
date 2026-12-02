# Line-level radiance in an M1 preview

Inspect the numerical result for each selected line in an existing M1 preview directory:

```powershell
.venv\Scripts\arspec simulate inspect-preview-lines reports\<preview-directory>
```

The command first checks the stored preview's static integrity. It then prints each transition ID,
wavelength in nm, intrinsic integrated line radiance in W m⁻² sr⁻¹, and its fraction of the sum
over selected lines, in selection order. These values come from the existing manifest and SI
arrays. No atomic population or instrument calculation is rerun, and no new physical data are
generated. The preview ID and manifest hash identify the source artifact; inconsistent arrays or
figure hashes cause the command to fail.

The line-radiance fraction is **not** a detector-count fraction: the latter also depends on the
instrument line-spread function, response, crop, exposure, and electronics. The preview assumes an
excitation temperature, not an electron temperature; it is neither a measurement nor a
calibration. Keep derived output local if the atomic snapshot's redistribution rights are unclear.

