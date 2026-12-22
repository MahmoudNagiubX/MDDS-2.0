import { expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { DemoNotice } from './DemoNotice'

it('stays hidden in normal builds', () => {
  render(<DemoNotice enabled={false} />)
  expect(screen.queryByRole('note')).toBeNull()
})

it('warns demo visitors and can be hidden', async () => {
  render(<DemoNotice enabled />)
  expect(screen.getByRole('note')).toHaveTextContent('never real health information')
  await userEvent.click(screen.getByRole('button', { name: 'Hide notice' }))
  expect(screen.queryByRole('note')).toBeNull()
})
