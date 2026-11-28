# Provenance

The diagnostic sources, tests and tools derive from `windows/ad103-msi` at
`gpu-unlock-ada` commit `ec937002dbef74de93470fae7e965efaeaa68405` and retain
their MIT licence. This application links no GPU unlock core or NVIDIA firmware.

The shared EDK2 headers in `../../../ad103-msi/uefi/vendor/edk2/Include` originate
from TianoCore commit `c1415771ac592ad8509351c46cd3cda4f38d7d52`, via
`impacifist/Windows-GPU-UNLOCK` commit `9352abd27480203ea146f766e7c96957912d148a`.
Their `headers.json` records the input hashes; retain the adjacent `License.txt`
and individual copyright notices. No EDK2 library binary is linked.
