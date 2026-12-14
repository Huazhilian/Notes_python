import warnings
import sys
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
        self.tableau[self.n+self.m_l, self.n+2*self.m_l: -1] = np.ones(self.m_l)
        self.tableau[-1-self.m_e, -1: -1] = np.ones(self.m_e)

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
            sys.exit(1)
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
                sys.exit(1)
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
            sys.exit(1)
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
                sys.exit(1)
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
        if self.tableau is None or abs(self.tableau[-1,-1]) > 1e-5:
            return None, None
        
        self.pivot_art()
        self.modify_tableau()
        self.primal_simplex()
        self.search_basis()

        B = self.tableau_init[:-1, self.index_map[self.basis]]
        self.B_inv = np.linalg.inv(B)
        return self.solution()

    def modify_b(self, b_ub_new=None, b_eq_new=None):
        self.search_basis()
        self.basis_init = self.basis.copy()

        if b_ub_new is not None:
            b_ub_new = np.concatenate((-b_ub_new[self.mask], b_ub_new[~self.mask]))
            self.b[:len(b_ub)] = b_ub_new
        if b_eq_new is not None:
            self.b[-len(b_eq_new):] = b_eq_new
            self.b[len(b_ub):] = b_eq_new

        b_RHS = self.B_inv@self.b
        self.tableau[:-1, -1] = b_RHS
        self.dual_simplex()

        self.B_inv = self.tableau[:-1,self.basis_init]@self.B_inv
        return self.solution()

    def modify_c(self, c_new):
        self.search_basis()
        self.basis_init = self.basis.copy()

        delta_c = c_new - self.c
        delta_c_ext = np.concatenate([delta_c,np.zeros(self.tableau.shape[1]-len(delta_c)-1)])
        self.search_basis()
        delta_c_b = delta_c_ext[self.basis]
        diff_c = delta_c_ext - delta_c_b@self.tableau[:-1,:-1]
        diff_z = self.tableau[:-1,-1]@delta_c_b
        self.tableau[-1,:-1] = self.tableau[-1,:-1] + diff_c
        self.tableau[-1,-1] = self.tableau[-1,-1] + diff_z
        self.c = c_new
        self.primal_simplex()

        self.B_inv = self.tableau[:-1,self.basis_init]@self.B_inv
        return self.solution()

    def add_constraint(self, A_ub_new, b_ub_new):
        self.search_basis()
        self.basis_init = self.basis.copy()
        
        m, n = self.tableau.shape
        row_insert = np.zeros((len(A_ub_new), n))
        row_insert[:,:A_ub_new.shape[1]] = A_ub_new
        self.tableau = np.insert(self.tableau, [-1], row_insert, axis=0)
        
        col_insert = np.zeros((m+len(A_ub_new), len(A_ub_new)))
        col_insert[-len(A_ub_new)-1:-1,:] = np.eye(len(A_ub_new))
        self.tableau = np.insert(self.tableau, [-1], col_insert, axis=1)
        self.basis_init = np.concatenate([self.basis_init, np.arange(self.tableau.shape[1]-len(b_ub_new)-1, self.tableau.shape[1]-1)])

        self.tableau[-1-len(b_ub_new):-1,-1] = b_ub_new
        self.A = np.vstack([self.A, A_ub_new])
        self.b = np.concatenate([self.b, b_ub_new])
        
        m, n = self.tableau.shape
        for i in range(len(self.basis)):
            for j in range(len(b_ub_new)):
                coeff = self.tableau[-j-2,self.basis[i]]
                self.tableau[-j-2,:] = self.tableau[-j-2,:] - coeff*self.tableau[i,:]

        self.dual_simplex()
        B_inv_p = np.eye(self.tableau.shape[0]-1)
        B_inv_p[:self.B_inv.shape[0],:self.B_inv.shape[1]] = self.B_inv
        B_inv_c = self.tableau[:-1,self.basis_init]
        self.B_inv = B_inv_c@B_inv_p
        return self.solution()

    def remove_constraint(self, index):
        index = index if index >= len(self.mask) else sum(self.mask[:index]) if self.mask[index] == 1 else sum(self.mask) + sum(~self.mask[:index])
        self.tableau_init = self.tableau.copy()
        
        for i in range(len(self.basis)):
            if self.basis[i] == self.n + index:
                if self.tableau[i,-1] > -self.tol:
                    self.tableau = np.delete(self.tableau, i, axis=0)
                    self.tableau = np.delete(self.tableau, self.basis[i], axis=1)
                    self.basis = np.delete(self.basis, i)
                    
                    B_c = self.tableau_init[:-1,:self.basis]
                    B_c = np.delete(B_c, i, axis=0)
                    B_inv_c = np.linalg.inv(B_c)
                    B_inv_p = np.delete(self.B_inv, i, axis=0)
                    B_inv_p = np.delete(B_inv_p, index, axis=1)
                    self.B_inv = B_inv_c@B_inv_p
                    self.search_basis()
                    return self.solution()
        
        m, n = self.tableau.shape[0]-1, self.tableau.shape[1]-1
        self.A = np.delete(self.A, index, axis=0)
        col = self.n + index
        ratios = []
        for i in range(m):
            if self.tableau[i, col] > 0:
                ratios.append(self.tableau[i, -1] / self.tableau[i, col])
            else:
                ratios.append(np.inf)
        row = np.argmin(ratios)
        if ratios[row] == np.inf:
            return None, None

        # Pivot
        pivot = self.tableau[row, col]
        self.tableau[row] /= pivot
        for i in range(m + 1):
            if i != row:
                self.tableau[i] -= self.tableau[i, col] * self.tableau[row]
        self.basis[row] = col
        
        self.tableau = np.delete(self.tableau, row, axis=0)
        self.tableau = np.delete(self.tableau, col, axis=1)
        self.basis = np.delete(self.basis, row)
        
        B_c = self.tableau_init[:-1,self.basis]
        B_c = np.delete(B_c, row, axis=0)
        B_inv_c = np.linalg.inv(B_c)
        B_inv_p = np.delete(self.B_inv, row, axis=0)
        B_inv_p = np.delete(B_inv_p, col-self.n, axis=1)
        self.B_inv = B_inv_c@B_inv_p

        self.primal_simplex()
        self.search_basis()
        self.basis_init = self.basis.copy()
        self.B_inv = self.tableau[:-1,self.basis_init]@self.B_inv
        return self.solution()
        
    def add_variable(self, a_new, c_new):
        self.A = np.insert(self.A, -1, a_new, axis=1)
        a_new = np.concatenate([-a_new[:len(self.mask)][self.mask], a_new[:len(self.mask)][~self.mask],a_new[len(self.mask):]]).reshape(-1,1)
        
        self.search_basis()
        self.basis_init = self.basis.copy()

        a_new = self.B_inv@a_new
        shadow_prices = self.tableau[:-1, -1]
        reduced_cost = c_new - shadow_prices@a_new
        col_insert = np.concatenate([a_new, np.array([reduced_cost]).reshape(-1,1)], axis=0)
        self.tableau = np.hstack([self.tableau[:,:-1], col_insert, self.tableau[:,-1].reshape(-1,1)])
        self.c = np.concatenate([self.c, c_new])
        self.n += 1

        self.primal_simplex()
        self.B_inv = self.tableau[:-1,self.basis_init]@self.B_inv
        return self.solution()
        
    def remove_variable(self, index):
        self.tableau_init = self.tableau.copy()
        m, n = self.tableau.shape
        
        for i in range(len(self.basis)):
            if self.basis[i] == index:
                ratios = []
                for j in range(n-1):
                    if self.tableau[i, j] > self.tol and j not in self.basis:
                        ratios.append(self.tableau[-1, j] / self.tableau[i, j])
                    else:
                        ratios.append(np.inf)
                col = np.argmin(ratios)
                if ratios[col] == np.inf:
                    return None, None
                
                # Pivot
                pivot = self.tableau[i, col]
                self.tableau[i] /= pivot
                for k in range(m):
                    if k != i:
                        self.tableau[k] -= self.tableau[k, col] * self.tableau[i]
                self.basis[i] = col
                
                self.A = np.delete(self.A, index, axis=1)
                self.c = np.delete(self.c, index)
                self.n -= 1
                self.tableau = np.delete(self.tableau, index, axis=1)
                
                B_c = self.tableau_init[:-1,self.basis]
                B_inv_c = np.linalg.inv(B_c)
                self.B_inv = B_inv_c@self.B_inv
                self.search_basis()
                self.basis_init = self.basis.copy()
                
                self.dual_simplex()
                self.B_inv = self.tableau[:-1,self.basis_init]@self.B_inv
                return self.solution()
        
        self.A = np.delete(self.A, index, axis=1)
        self.c = np.delete(self.c, index)
        self.n -= 1
        self.tableau = np.delete(self.tableau, index, axis=1)
        self.search_basis()
        return self.solution()
        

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