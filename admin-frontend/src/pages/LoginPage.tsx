import { useState } from 'react'
import { Alert, Button, Card, Form, Input, Spin, Typography } from 'antd'
import { Navigate, useNavigate } from 'react-router-dom'
import { ApiError } from '../auth/api.ts'
import { useAuth } from '../auth/AuthContext.tsx'

interface LoginForm {
  karyawan_id: string
  password: string
}

export default function LoginPage() {
  const { login, isAuthenticated, loading } = useAuth()
  const navigate = useNavigate()
  const [form] = Form.useForm<LoginForm>()
  const [submitting, setSubmitting] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)

  if (loading) {
    return (
      <div className="auth-screen">
        <Spin size="large" />
      </div>
    )
  }

  if (isAuthenticated) {
    return <Navigate to="/" replace />
  }

  const onFinish = async (values: LoginForm) => {
    setSubmitting(true)
    setFormError(null)
    form.setFields([
      { name: 'karyawan_id', errors: [] },
      { name: 'password', errors: [] },
    ])
    try {
      await login(values.karyawan_id.trim(), values.password)
      navigate('/', { replace: true })
    } catch (error: unknown) {
      const detail = error instanceof Error ? error.message : 'Sign in failed.'
      setFormError(detail)
      const field = error instanceof ApiError ? error.field : undefined
      if (field === 'karyawan_id' || field === 'password') {
        form.setFields([{ name: field, errors: [detail] }])
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="auth-screen">
      <Card className="auth-card">
        <Typography.Title level={3} style={{ textAlign: 'center', marginTop: 0 }}>
          B2B System
        </Typography.Title>
        <Typography.Paragraph type="secondary" style={{ textAlign: 'center' }}>
          Sign in with your HRD employee ID and password.
        </Typography.Paragraph>
        {formError ? (
          <Alert type="error" showIcon title={formError} style={{ marginBottom: 16 }} />
        ) : null}
        <Form<LoginForm> form={form} layout="vertical" onFinish={onFinish} requiredMark={false}>
          <Form.Item
            name="karyawan_id"
            label="ID Karyawan"
            rules={[{ required: true, message: 'Enter your employee ID.' }]}
          >
            <Input placeholder="7 digits" autoComplete="username" maxLength={7} autoFocus />
          </Form.Item>
          <Form.Item
            name="password"
            label="Password"
            rules={[{ required: true, message: 'Enter your password.' }]}
          >
            <Input.Password autoComplete="current-password" />
          </Form.Item>
          <Button type="primary" htmlType="submit" block loading={submitting}>
            Sign in
          </Button>
        </Form>
      </Card>
    </div>
  )
}
