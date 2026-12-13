import { useState } from 'react'
import { Alert, App as AntApp, Button, Card, Descriptions, Form, Input, Typography } from 'antd'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext.tsx'
import PasswordWarning from '../auth/PasswordWarning.tsx'

/** Sidebar → Account → Settings: the signed-in account, Change Password, Log Out. */
export default function SettingsPage() {
  const { user, changePassword, logout } = useAuth()
  const navigate = useNavigate()
  const { message } = AntApp.useApp()
  const [form] = Form.useForm<{ new_password: string }>()
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [loggingOut, setLoggingOut] = useState(false)

  const save = async (values: { new_password: string }) => {
    setSaving(true)
    setError(null)
    try {
      await changePassword(values.new_password)
      form.resetFields()
      message.success('Password updated.')
    } catch (failure: unknown) {
      setError(failure instanceof Error ? failure.message : 'Could not update the password.')
    } finally {
      setSaving(false)
    }
  }

  const onLogout = async () => {
    setLoggingOut(true)
    try {
      await logout()
      navigate('/login', { replace: true })
    } catch (failure: unknown) {
      message.error(failure instanceof Error ? failure.message : 'Log out failed.')
      setLoggingOut(false)
    }
  }

  return (
    <div className="page-card">
      <div className="page-heading">
        <Typography.Title level={3}>Settings</Typography.Title>
      </div>
      <Card size="small" title="Account" style={{ marginBottom: 16 }}>
        <Descriptions size="small" column={1}>
          <Descriptions.Item label="Karyawan Id">{user?.karyawan_id}</Descriptions.Item>
          <Descriptions.Item label="Nama">{user?.nama}</Descriptions.Item>
        </Descriptions>
      </Card>
      <Card size="small" title="Change Password" style={{ marginBottom: 16, maxWidth: 560 }}>
        <PasswordWarning />
        {error && <Alert type="error" showIcon title={error} style={{ marginBottom: 16 }} />}
        <Form form={form} layout="vertical" requiredMark={false} onFinish={(values) => void save(values)}>
          <Form.Item name="new_password" label="New Password" rules={[{ required: true, message: 'Enter a new password.' }]}>
            <Input.Password autoComplete="new-password" />
          </Form.Item>
          <Button type="primary" htmlType="submit" loading={saving}>
            Save Password
          </Button>
        </Form>
      </Card>
      <Card size="small" title="Log Out">
        <Button danger loading={loggingOut} onClick={() => void onLogout()}>
          Log Out
        </Button>
      </Card>
    </div>
  )
}
