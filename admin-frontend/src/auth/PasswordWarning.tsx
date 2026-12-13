import { Alert } from 'antd'

/** Shown wherever the password is changed: it is the HRD account password, shared by every platform that signs in
 *  through HRD (map/processes/sign-in.md). In Indonesian at the owner's request (2026-12-13). */
export default function PasswordWarning() {
  return (
    <Alert
      type="warning"
      showIcon
      style={{ marginBottom: 16 }}
      title="Perhatian: ini mengubah data login Anda di semua platform"
      description="Password ini adalah password akun HRD Anda. Jika diubah, password baru langsung berlaku untuk login di semua platform yang memakai akun HRD, termasuk portal HRD dan sistem B2B ini. Gunakan password baru tersebut untuk masuk ke semua platform."
    />
  )
}
