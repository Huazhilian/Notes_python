import warnings
import numpy as np
np.set_printoptions(precision=2, suppress=True)

class Two_Phase_Simplex:
    def __init__(self, c, A_eq=None, A_ub=None, b_eq=None, b_ub=None):
        """
        Maximize c^T x subject to constraints:
        A_eq x = b_eq
        A_ub x <= b_ub
        """
        """
        tab | n | m_l | m_l | m_u | m_e | 1
        ---- ----- -------- --- --- -----
        m_l | A_l | -I_lba | I_lbs | 0 | b_lb
        m_u | A_u | 0 | 0 | I_ubs | 0 | b_ub
        m_e | A_eq | 0 | 0 | 0 | I_eqa | b_eq
        ---- --- --- --- --- --- ---
        z_1 | 0 | 0 | 1 | 0 | 1 | 0
        z_2 | c_2 | 0 | 0 | 0 | 0 | 0
        """
        # Initialize
        if A_eq is None:
            if A_ub is None:
                self.A = None
                return
            else:
                A_eq = np.empty((0,A_ub.shape[1]))
                b_eq = np.empty(0)
        elif A_ub is None:
            A_ub = np.empty((0,A_eq.shape[1]))
            b_ub = np.empty(0)

        self.A_ub0 = A_ub.copy()
        self.b_ub0 = b_ub.copy()
        self.A_eq0 = A_eq.copy()
        self.b_eq0 = b_eq.copy()

        # Flip signs for inequality constraints
        A_u = np.empty((0,A_ub.shape[1]))
        A_l = np.empty((0,A_ub.shape[1]))
        b_u = np.empty(0)
        b_l = np.empty(0)
        
        mask = np.ones(len(b_ub), dtype=bool)
        for i in range(len(b_ub)):
            if b_ub[i] < 0:
                A_l = np.concatenate([A_l, [A_ub[i, :]*-1]], axis=0)
                b_l = np.concatenate([b_l, [b_ub[i]*-1]])
            else:
                A_u = np.concatenate([A_u, [A_ub[i, :]]], axis=0)
                b_u = np.concatenate([b_u, [b_ub[i]]])
                mask[i] = 0
        
        # Flip signs for equality constraints
        for i in range(len(b_eq)):
            if b_eq[i] < 0:
                A_eq[i, :] *= -1
                b_eq[i] *= -1

        # Add slack/surplus and artificial vars
        self.A = np.vstack([A_l, A_u, A_eq])
        self.b = np.concatenate([b_l, b_u, b_eq])
        self.c = c

        self.n, self.m_l, self.m_u, self.m_e = len(c), len(A_l), len(A_u), len(A_eq)
        self.n_1 = self.n + 2*self.m_l + self.m_u + self.m_e
        self.m_1 = self.m_l + self.m_u + self.m_e
        
        self.tol = 1e-9
        self.tableau = None
        self.basis = None
        self.mask = mask

        self.basis_init = None
        self.tableau_init = None
        self.index_map = None
        self.B_inv = None

        self.status = 0

    def create_tableau(self):
        if self.A is None:
            return None, None
        # PHASE 1: Find a feasible point
        self.tableau = np.zeros((self.m_1 + 1, self.n_1 + 1))
        self.tableau[:-1, :self.n] = self.A
        self.tableau[:-1, -1] = self.b
        self.tableau[:-1, self.n + self.m_l: -1] = np.eye(self.m_1)
        self.tableau[:self.m_l, self.n:self.n + self.m_l] = -np.eye(self.m_l) # Artificials
        self.tableau[-1, -1-self.m_e: -1] = 1

        for i in range(self.m_1):
            if i < self.m_l or i >= self.m_l + self.m_u and i < self.m_1:
                self.tableau[-1, :] -= self.tableau[i, :]

    def search_basis(self):
        m, n = self.tableau.shape[0]-1, self.tableau.shape[1]-1
        self.basis = np.empty(m, dtype=int)
        for i in range(m):
            for j in range(n):
                col = self.tableau[:-1, j]
                if np.isclose(col[i], 1, atol=self.tol) and np.all(np.isclose(np.delete(col, i), 0, atol=self.tol)):
                    self.basis[i] = j
                    break

    def primal_simplex(self):
        if np.any(self.tableau[:-1, -1] < -self.tol):
            self.status = -1
            warnings.warn("Primal problem is infeasible")
            return
        m, n = self.tableau.shape
        self.search_basis()
        while True:
            # Choose the entering variable
            col = np.argmin(self.tableau[-1, :-1])
            if self.tableau[-1, col] >= 0:
                break  # OPTIMAL

            # Choose leaving variable using minimum ratio test
            ratios = []
            for i in range(m-1):
                if self.tableau[i, col] > 0:
                    ratios.append(self.tableau[i, -1] / self.tableau[i, col])
                else:
                    ratios.append(np.inf)
            row = np.argmin(ratios)
            if ratios[row] == np.inf:
                self.status = 1
                warnings.warn("Unbounded solution")
                return

            # Pivot
            pivot = self.tableau[row, col]
            self.tableau[row] /= pivot
            for i in range(m):
                if i != row:
                    self.tableau[i] -= self.tableau[i, col] * self.tableau[row]
            self.basis[row] = col

    def dual_simplex(self):
        """
        Dual simplex method.
        Assumes:
        c >= 0 (dual feasible)
        i.e. tableau[-1, : -1] <= 0
        Until:
        b >= 0 (primal feasible)
        """
        if np.any(self.tableau[-1, :-1] < 0):
            self.status = -2
            warnings.warn("Dual problem is infeasible")
            return
        m, n = self.tableau.shape
        self.search_basis()
        # Dual feasible
        while True:
            # Step 1: choose leaving variable (most negative RHS)
            row = np.argmin(self.tableau[:m-1, -1])
            if self.tableau[row, -1] >= -self.tol:
                break  # PRIMAL FEASIBLE → OPTIMAL

            # Step 2: choose entering variable
            ratios = []
            for j in range(n-1):
                if self.tableau[row, j] < -self.tol:
                    ratios.append(self.tableau[-1, j] / self.tableau[row, j])
                else:
                    ratios.append(np.inf)

            col = np.argmin(ratios)
            if ratios[col] == np.inf:
                self.status = 2
                warnings.warn("Unbounded solution")
                return

            # Step 3: Pivot
            pivot = self.tableau[row, col]
            self.tableau[row] /= pivot
            for i in range(m):
                if i != row:
                    self.tableau[i] -= self.tableau[i, col] * self.tableau[row]
            self.basis[row] = col
        
    def pivot_art(self):
        i = 0
        while i < self.m_1:
            cond_1 = (self.basis[i] >= self.n+self.m_l and self.basis[i] < self.n+2*self.m_l)
            cond_2 = (self.basis[i] >= self.n+2*self.m_l+self.m_u and self.basis[i] < self.n_1)
            if cond_1 or cond_2:
                if np.all(self.tableau[i, :self.n + self.m_l] <= self.tol) and np.all(self.tableau[i, self.n + 2*self.m_l:self.n + 2*self.m_l + self.m_u] <= self.tol):
                    self.tableau = np.delete(self.tableau, i, axis=0)
                    self.m_1 -= 1
                    np.delete(self.basis, i)
                    continue
                else:
                    for j in range(self.n_1):
                        if j < self.n + self.m_l or j >= self.n + 2*self.m_l and j < self.n + 2*self.m_l + self.m_u:
                            if self.tableau[i, j] > self.tol:
                                pivot = self.tableau[i, j]
                                self.tableau[i] /= pivot
                                for k in range(self.m_1 + 1):
                                    if k != i:
                                        self.tableau[k] -= self.tableau[k, j] * self.tableau[i]
                                self.basis[i] = j
            i += 1

    def modify_tableau(self):  
        mask = np.ones(self.tableau.shape[1], dtype=bool)
        mask[self.n + self.m_l:self.n + 2*self.m_l] = False
        mask[-1-self.m_e: -1] = False
        self.index_map = np.arange(self.tableau.shape[1]-1)
        self.index_map = self.index_map[mask[:-1]]
        
        self.tableau = self.tableau[:, mask]
        self.tableau[-1, : ] = 0
        self.tableau[-1, : self.n] = -self.c
        for i in range(len(self.basis)):
            if self.basis[i] >= self.n + 2*self.m_l and self.basis[i] < self.n + 2*self.m_l + self.m_u:
                self.basis[i] -= self.m_l

        for i in range(self.m_1):
            basic_col = self.basis[i]
            if basic_col < self.n: 
                coeff = self.tableau[-1, basic_col]
                if abs(coeff) > self.tol:
                    self.tableau[-1, :] -= coeff * self.tableau[i, :]
        
    def solution(self):
        if self.status != 0:
            return None, None
        m = self.tableau.shape[0] - 1
        x = np.zeros(self.n)
        self.search_basis()
        for i in range(m):
            basic_col = self.basis[i]
            if basic_col < self.n: 
                x[basic_col] = self.tableau[i, -1]
        
        z = self.tableau[-1, -1]
        return x, z

    def solve(self):
        self.create_tableau()
        self.tableau_init = self.tableau.copy()
        self.search_basis()
        self.primal_simplex()
        if self.status != 0:
            return None, None
        if self.tableau is None or abs(self.tableau[-1,-1]) > 1e-5:
            return None, None
        
        self.pivot_art()
        self.modify_tableau()
        self.primal_simplex()
        self.search_basis()

        B = self.tableau_init[:-1, self.index_map[self.basis]]
        self.B_inv = np.linalg.inv(B)
        return self.solution()

    def _rebuild(self):
        self.__init__(c=self.c.copy(), A_eq=self.A_eq0, A_ub=self.A_ub0,
                      b_eq=self.b_eq0, b_ub=self.b_ub0)
        return self.solve()

    def modify_b(self, b_ub_new=None, b_eq_new=None):
        if b_ub_new is not None:
            self.b_ub0 = np.asarray(b_ub_new).copy()
        if b_eq_new is not None:
            self.b_eq0 = np.asarray(b_eq_new).copy()
        return self._rebuild()

    def modify_c(self, c_new):
        self.c = np.asarray(c_new).copy()
        return self._rebuild()

    def add_constraint(self, A_ub_new, b_ub_new):
        self.A_ub0 = np.vstack([self.A_ub0, A_ub_new])
        self.b_ub0 = np.concatenate([self.b_ub0, b_ub_new])
        return self._rebuild()

    def remove_constraint(self, index):
        self.A_ub0 = np.delete(self.A_ub0, index, axis=0)
        self.b_ub0 = np.delete(self.b_ub0, index)
        return self._rebuild()
        
    def add_variable(self, a_new, c_new):
        self.A_ub0 = np.hstack([self.A_ub0, np.asarray(a_new[:-len(self.A_eq0)]).reshape(-1, 1)])
        self.A_eq0 = np.hstack([self.A_eq0, np.asarray(a_new[-len(self.A_eq0):]).reshape(-1, 1)])
        self.c = np.append(self.c, c_new)
        return self._rebuild()

    def remove_variable(self, index):
        self.A_ub0 = np.delete(self.A_ub0, index, axis=1)
        self.A_eq0 = np.delete(self.A_eq0, index, axis=1)
        self.c = np.delete(self.c, index)
        return self._rebuild()
        

c = np.array([1, -3, 2])
A_ub = np.array([[1, -1, 1], [-2, 2, -3], [5, 1, -6]])
A_eq = np.array([[1, 2, -3]])
b_ub = np.array([4, -2, 1])
b_eq = np.array([-1])

solver = Two_Phase_Simplex(c=c, A_ub=A_ub, A_eq=A_eq, b_ub=b_ub, b_eq=b_eq)
x, fun = solver.solve()
print("Two-Phase Result:")
print(f"x* = {x}")
print(f"f(x*) = {fun}")

b_ub_new = np.array([4, 2, 3])
b_eq_new = np.array([3])
x_1, fun_1 = solver.modify_b(b_ub_new=b_ub_new)
print("Modified b Result 1:")
print(f"x* = {x_1}")
print(f"f(x*) = {fun_1}")

c_new = np.array([2, -1, 2])
x_2, fun_2 = solver.modify_c(c_new=c_new)
print("Modified c Result 2:")
print(f"x* = {x_2}")
print(f"f(x*) = {fun_2}")

A_ub_new = np.array([[1, 1, 1], [1, 0, 0]])
b_ub_new = np.array([5, 1])
x_3, fun_3 = solver.add_constraint(A_ub_new=A_ub_new, b_ub_new=b_ub_new)
print("Added constraint Result 3:")
print(f"x* = {x_3}")
print(f"f(x*) = {fun_3}")

x_4, fun_4 = solver.remove_constraint(index=4)
print("Removed constraint Result 4:")
print(f"x* = {x_4}")
print(f"f(x*) = {fun_4}")

a_new = np.array([1, 0, 2, -2, -1])
c_new = np.array([1])
x_5, fun_5 = solver.add_variable(a_new=a_new, c_new=c_new)
print("Added Variable Result 5:")
print(f"x* = {x_5}")
print(f"f(x*) = {fun_5}")

x_6, fun_6 = solver.remove_variable(index=1)
print("Removed Variable Result 6:")
print(f"x* = {x_6}")
print(f"f(x*) = {fun_6}")